import asyncio
import json
import os
from pathlib import Path

import httpx
import pandas as pd
from dotenv import load_dotenv
from openai import AsyncOpenAI
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms import llm_factory
from ragas.metrics.collections import (
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)


ROOT = Path(__file__).resolve().parents[1]
INPUT_CSV = ROOT / "evaluation" / "data" / "questions.csv"
OUTPUT_XLSX = ROOT / "evaluation" / "results" / "ragas_results.xlsx"

load_dotenv(ROOT / "backend" / ".env")

API_BASE = os.getenv("EVAL_API_BASE", "http://127.0.0.1:5000/api/").rstrip("/") + "/"
RAGAS_MODEL = os.getenv("RAGAS_MODEL", "gpt-4o-mini")


class ColabEmbeddings(BaseRagasEmbedding):
    """Adapt the project's Colab /embed endpoint to Ragas."""

    def __init__(self, base_url: str, api_key: str):
        super().__init__()
        self.client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={
                "Authorization": f"Bearer {api_key}",
                "ngrok-skip-browser-warning": "1",
            },
            timeout=120,
        )

    def embed_texts(self, texts: list[str], **kwargs) -> list[list[float]]:
        if not texts:
            return []

        response = self.client.post("embed", json={"texts": texts})
        response.raise_for_status()

        vectors = response.json().get("vectors")
        if (
            not isinstance(vectors, list)
            or len(vectors) != len(texts)
            or any(not isinstance(vector, list) or not vector for vector in vectors)
        ):
            raise ValueError("Colab trả về embedding không hợp lệ.")

        return vectors

    def embed_text(self, text: str, **kwargs) -> list[float]:
        return self.embed_texts([text])[0]

    async def aembed_texts(self, texts: list[str], **kwargs) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_texts, texts)

    async def aembed_text(self, text: str, **kwargs) -> list[float]:
        return (await self.aembed_texts([text]))[0]


def read_chat_event(response: httpx.Response) -> dict:
    response.raise_for_status()
    body = response.content.decode("utf-8-sig")

    for block in body.strip().split("\n\n"):
        data_lines = [
            line[5:].strip()
            for line in block.splitlines()
            if line.startswith("data:")
        ]
        data = "\n".join(data_lines)
        if data and data != "[DONE]":
            event = json.loads(data)
            if event.get("error"):
                raise RuntimeError(event["error"])
            return event

    raise RuntimeError("Backend không trả về sự kiện chat.")


def post_chat(client: httpx.Client, csrf_token: str, payload: dict) -> dict:
    response = client.post(
        "chat",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )
    return read_chat_event(response)


def ask_chatbot(
    client: httpx.Client,
    csrf_token: str,
    question: str,
) -> tuple[str, list[str], str]:
    proposal = post_chat(client, csrf_token, {"message": question})
    conversation_id = proposal.get("conversation_id")
    message_id = proposal.get("message_id")

    if not conversation_id or not message_id:
        raise RuntimeError("Không nhận được ID hội thoại/đề xuất từ backend.")

    try:
        pending = (proposal.get("answer_data") or {}).get("pending_intent")
        if not pending:
            raise RuntimeError(
                f"Chatbot không tạo đề xuất thủ tục cho câu hỏi: {question}"
            )

        candidates = pending.get("candidates") or []
        fields = pending.get("fields") or []
        if not candidates:
            raise RuntimeError(
                f"Không tìm thấy thủ tục phù hợp cho câu hỏi: {question}"
            )
        if not fields:
            raise RuntimeError(
                "Chatbot không nhận diện được mục cần tra cứu. "
                "Hãy diễn đạt rõ câu hỏi hoặc bổ sung trường tra cứu cho bộ dữ liệu."
            )

        candidate = candidates[0]
        final_event = post_chat(
            client,
            csrf_token,
            {
                "message": "Xác nhận nội dung tra cứu.",
                "conversation_id": conversation_id,
                "procedure_id": candidate["id"],
                "intent_action": "confirm",
                "proposal_id": message_id,
                "fields": fields,
                "details": pending.get("details", ""),
            },
        )

        answer = str(final_event.get("delta", "")).strip()
        sources = final_event.get("sources") or []
        contexts = [
            str(source["content"]).strip()
            for source in sources
            if source.get("content")
        ]

        if not answer:
            raise RuntimeError(f"Chatbot trả câu trả lời rỗng: {question}")

        return answer, contexts, candidate.get("name", "")

    finally:
        deletion = client.delete(
            f"conversations/{conversation_id}",
            headers={"X-CSRF-Token": csrf_token},
        )
        deletion.raise_for_status()


async def score_sample(
    question: str,
    reference: str,
    response: str,
    contexts: list[str],
    metrics: dict,
) -> dict:
    faithfulness = await metrics["faithfulness"].ascore(
        user_input=question,
        response=response,
        retrieved_contexts=contexts,
    )
    answer_relevancy = await metrics["answer_relevancy"].ascore(
        user_input=question,
        response=response,
    )
    context_recall = await metrics["context_recall"].ascore(
        user_input=question,
        reference=reference,
        retrieved_contexts=contexts,
    )
    context_precision = await metrics["context_precision"].ascore(
        user_input=question,
        reference=reference,
        retrieved_contexts=contexts,
    )

    return {
        "faithfulness": faithfulness.value,
        "answer_relevancy": answer_relevancy.value,
        "context_recall": context_recall.value,
        "context_precision": context_precision.value,
    }


async def main():
    required_env = [
        "EVAL_USERNAME",
        "EVAL_PASSWORD",
        "OPENAI_API_KEY",
        "COLAB_URL",
        "COLAB_API_KEY",
    ]
    missing = [name for name in required_env if not os.getenv(name)]
    if missing:
        raise EnvironmentError(
            "Thiếu biến môi trường: " + ", ".join(missing)
        )

    if not INPUT_CSV.is_file():
        raise FileNotFoundError(f"Không tìm thấy CSV: {INPUT_CSV}")

    frame = pd.read_csv(INPUT_CSV, encoding="utf-8-sig", keep_default_na=False)
    if not {"question", "ground_truth"}.issubset(frame.columns):
        raise ValueError("CSV cần có hai cột: question,ground_truth")
    if frame.empty:
        raise ValueError("CSV không có dữ liệu.")

    llm = llm_factory(
        RAGAS_MODEL,
        client=AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"]),
    )
    embeddings = ColabEmbeddings(
        os.environ["COLAB_URL"],
        os.environ["COLAB_API_KEY"],
    )
    metrics = {
        "faithfulness": Faithfulness(llm=llm),
        "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=embeddings),
        "context_recall": ContextRecall(llm=llm),
        "context_precision": ContextPrecision(llm=llm),
    }

    api = httpx.Client(
        base_url=API_BASE,
        timeout=httpx.Timeout(300.0, read=600.0),
    )
    results = []

    try:
        login = api.post(
            "auth/login",
            json={
                "username": os.environ["EVAL_USERNAME"],
                "password": os.environ["EVAL_PASSWORD"],
            },
        )
        login.raise_for_status()
        csrf_token = login.json().get("csrf_token")
        if not csrf_token:
            raise RuntimeError("Backend không trả về CSRF token.")

        for index, row in frame.iterrows():
            question = str(row["question"]).strip()
            reference = str(row["ground_truth"]).strip()
            if not question or not reference:
                raise ValueError(f"Dòng CSV {index + 2} bị thiếu dữ liệu.")

            print(f"[{index + 1}/{len(frame)}] Đang xử lý câu hỏi…")
            answer, contexts, procedure = ask_chatbot(
                api, csrf_token, question
            )
            scores = await score_sample(
                question, reference, answer, contexts, metrics
            )

            results.append({
                "procedure": procedure,
                "response": answer,
                "retrieved_contexts": json.dumps(contexts, ensure_ascii=False),
                **scores,
            })

            print(
                f"  Faithfulness={scores['faithfulness']:.3f}, "
                f"Answer Relevancy={scores['answer_relevancy']:.3f}, "
                f"Context Recall={scores['context_recall']:.3f}, "
                f"Context Precision={scores['context_precision']:.3f}"
            )
    finally:
        api.close()
        embeddings.client.close()

    details = pd.concat(
        [frame.reset_index(drop=True), pd.DataFrame(results)],
        axis=1,
    )
    metric_columns = [
        "faithfulness",
        "answer_relevancy",
        "context_recall",
        "context_precision",
    ]
    summary = pd.DataFrame({
        "metric": metric_columns,
        "mean_score": [details[column].mean() for column in metric_columns],
    })

    OUTPUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        details.to_excel(writer, sheet_name="results", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)

    print(f"Đã lưu kết quả tại: {OUTPUT_XLSX}")


if __name__ == "__main__":
    asyncio.run(main())