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

API_BASE = os.getenv(
    "EVAL_API_BASE",
    "http://127.0.0.1:5000/api/",
).rstrip("/") + "/"
RAGAS_MODEL = os.getenv("RAGAS_MODEL", "gpt-4o-mini")
RAGAS_EMBEDDING_MODEL = os.getenv("RAGAS_EMBEDDING_MODEL", "text-embedding-3-small")

# Chat không cho chọn trường tổng hợp quy trình process_description.
ALLOWED_FIELDS = {
    "applicable_subjects",
    "prerequisites",
    "fee",
    "processing_time",
    "required_documents",
    "receiving_agency",
}

# Các cụm hỏi tổng quát về thủ tục (cần truy xuất đủ điều kiện, hồ sơ, nơi nộp và thời hạn)
GENERAL_PROCEDURE_PHRASES = (
    "có cần làm thủ tục",
    "có phải làm thủ tục",
    "cần làm thủ tục gì",
    "làm thủ tục gì",
    "thực hiện thủ tục gì",
    "cần thực hiện thủ tục",
    "phải thực hiện thủ tục",
    "thủ tục như thế nào",
    "thủ tục gì để",
    "giải quyết như thế nào",
    "xử lý ra sao",
    "hướng dẫn tôi",
    "tổng hợp toàn bộ",
    "bắt đầu từ đâu",
    "khác nhau ở",
    "sự khác nhau",
    "phân biệt",
)

FIELD_RULES = (
    (
        "prerequisites",
        (
            "điều kiện",
            "có được không",
            "có thể đăng ký không",
            "có được cấp",
            "có được ghi nhận",
            "có được xác nhận",
            "có được hợp",
            "có được tách",
            "còn giá trị",
            "có bắt buộc",
            "có cần đăng ký",
            "có phải đăng ký",
            "những trường hợp nào",
            "khi nào tôi làm",
            "khi nào phải làm",
        ),
    ),
    (
        "fee",
        (
            "lệ phí",
            "miễn thuế",
            "miễn phí",
            "mất phí",
            "bao nhiêu tiền",
            "mất tiền",
            "chi phí",
            "khoản nào",
        ),
    ),
    (
        "processing_time",
        (
            "bao lâu",
            "thời hạn",
            "thời gian",
            "mấy ngày",
            "ngày hẹn",
            "khi nào",
            "nộp trễ",
            "nếu chậm",
        ),
    ),
    (
        "required_documents",
        (
            "hồ sơ",
            "giấy tờ",
            "biểu mẫu",
            "mẫu đơn",
            "cần chuẩn bị",
            "nộp gì",
            "thay thế",
            "scan",
            "số hóa",
            "bản gốc",
        ),
    ),
    (
        "receiving_agency",
        (
            "cơ quan nào",
            "cơ quan tiếp nhận",
            "cơ quan giải quyết",
            "nộp ở đâu",
            "nộp tại đâu",
            "nơi nộp",
            "cách nộp",
            "nộp như thế nào",
            "trực tuyến",
            "kiểm tra hồ sơ",
            "liên hệ cơ quan",
            "quy trình",
        ),
    ),
    (
        "applicable_subjects",
        (
            "đối tượng nào",
            "ai được",
            "ai có thể",
            "đối tượng áp dụng",
        ),
    ),
)


class OpenAIRagasEmbeddings(BaseRagasEmbedding):
    """Use OpenAI Embeddings directly so Ragas scoring does not depend on Colab /embed."""

    def __init__(self, client: AsyncOpenAI, model: str = "text-embedding-3-small"):
        super().__init__()
        self.client = client
        self.model = model

    async def aembed_texts(
        self,
        texts: list[str],
        **kwargs,
    ) -> list[list[float]]:
        if not texts:
            return []

        response = await self.client.embeddings.create(
            model=self.model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    async def aembed_text(
        self,
        text: str,
        **kwargs,
    ) -> list[float]:
        return (await self.aembed_texts([text]))[0]

    def embed_texts(self, texts: list[str], **kwargs) -> list[list[float]]:
        return asyncio.run(self.aembed_texts(texts, **kwargs))

    def embed_text(self, text: str, **kwargs) -> list[float]:
        return self.embed_texts([text], **kwargs)[0]


def read_chat_event(response: httpx.Response) -> dict:
    response.raise_for_status()
    body = response.content.decode("utf-8-sig").replace("\r\n", "\n")
    events = []

    for block in body.strip().split("\n\n"):
        data_lines = [
            line[5:].lstrip()
            for line in block.splitlines()
            if line.startswith("data:")
        ]
        data = "\n".join(data_lines)
        if not data or data == "[DONE]":
            continue

        event = json.loads(data)
        if event.get("error"):
            raise RuntimeError(event["error"])
        events.append(event)

    saved_event = next(
        (event for event in reversed(events) if event.get("saved") is True),
        None,
    )
    if saved_event is None:
        raise RuntimeError("Backend không trả về sự kiện chat đã lưu.")

    answer = "".join(
        event["delta"]
        for event in events
        if isinstance(event.get("delta"), str)
    )
    if not answer:
        answer = str(saved_event.get("delta", ""))

    return {
        **saved_event,
        "delta": answer,
    }


def post_chat(
    client: httpx.Client,
    csrf_token: str,
    payload: dict,
) -> dict:
    response = client.post(
        "chat",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )
    return read_chat_event(response)


def optional_cell(row: pd.Series, name: str) -> str:
    if name not in row.index:
        return ""
    value = row[name]
    return "" if value is None else str(value).strip()


def parse_fields(value: str, row_number: int) -> list[str]:
    fields = list(dict.fromkeys(
        field.strip()
        for field in value.replace(",", ";").split(";")
        if field.strip()
    ))
    invalid = [field for field in fields if field not in ALLOWED_FIELDS]
    if invalid:
        raise ValueError(
            f"Dòng CSV {row_number}: trường không hợp lệ {invalid}. "
            f"Các trường được phép: {sorted(ALLOWED_FIELDS)}"
        )
    return fields


def infer_fields(question: str) -> list[str]:
    normalized_question = question.casefold()
    matched_fields: list[str] = []

    if any(phrase in normalized_question for phrase in GENERAL_PROCEDURE_PHRASES):
        matched_fields.extend([
            "prerequisites",
            "required_documents",
            "receiving_agency",
            "processing_time",
        ])

    for field, phrases in FIELD_RULES:
        if any(phrase in normalized_question for phrase in phrases):
            matched_fields.append(field)

    return list(dict.fromkeys(matched_fields))


def select_candidate(
    candidates: list[dict],
    requested_id: str,
    requested_name: str,
    row_number: int,
) -> dict:
    if not candidates:
        raise RuntimeError(
            f"Dòng CSV {row_number}: chatbot không đề xuất thủ tục nào."
        )

    if requested_id:
        match = next(
            (item for item in candidates if item.get("id") == requested_id),
            None,
        )
        if not match:
            raise RuntimeError(
                f"Dòng CSV {row_number}: procedure_id={requested_id!r} "
                "không nằm trong danh sách đề xuất của chatbot."
            )
        return match

    if requested_name:
        match = next(
            (
                item for item in candidates
                if str(item.get("name", "")).casefold()
                == requested_name.casefold()
            ),
            None,
        )
        if not match:
            raise RuntimeError(
                f"Dòng CSV {row_number}: procedure={requested_name!r} "
                "không khớp tên thủ tục trong danh sách chatbot đề xuất."
            )
        return match

    return candidates[0]


def ask_chatbot(
    client: httpx.Client,
    csrf_token: str,
    question: str,
    row: pd.Series,
    row_number: int,
) -> tuple[str, list[str], dict, list[str], str]:
    proposal = post_chat(client, csrf_token, {"message": question})
    conversation_id = proposal.get("conversation_id")
    message_id = proposal.get("message_id")

    if not conversation_id or not message_id:
        raise RuntimeError(
            f"Dòng CSV {row_number}: thiếu ID hội thoại hoặc đề xuất."
        )

    try:
        pending = (proposal.get("answer_data") or {}).get("pending_intent")
        if not pending:
            raise RuntimeError(
                f"Dòng CSV {row_number}: chatbot không tạo đề xuất ý định."
            )

        candidates = pending.get("candidates") or []
        candidate = select_candidate(
            candidates,
            requested_id=optional_cell(row, "procedure_id"),
            requested_name=optional_cell(row, "procedure"),
            row_number=row_number,
        )
        csv_fields = optional_cell(row, "fields")
        if csv_fields:
            fields = parse_fields(csv_fields, row_number)
            field_source = "CSV"
        else:
            fields = infer_fields(question)
            if fields:
                field_source = "question_rules"
            else:
                fields = [
                    field for field in (pending.get("fields") or [])
                    if field in ALLOWED_FIELDS
                ]
                if fields:
                    field_source = "backend_intent"
                else:
                    fields = [
                        "prerequisites",
                        "required_documents",
                        "receiving_agency",
                        "processing_time",
                    ]
                    field_source = "default_fallback"

        details = optional_cell(row, "details") or pending.get("details", "")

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
                "details": details,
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
            raise RuntimeError(
                f"Dòng CSV {row_number}: chatbot trả câu trả lời rỗng."
            )

        return answer, contexts, candidate, fields, field_source

    finally:
        try:
            deletion = client.delete(
                f"conversations/{conversation_id}",
                headers={"X-CSRF-Token": csrf_token},
            )
            deletion.raise_for_status()
        except Exception:
            pass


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


def save_results_excel(
    frame: pd.DataFrame,
    results: list[dict],
    output_path: Path,
) -> None:
    """Ghi toàn bộ kết quả đã chạy tới thời điểm hiện tại ra file Excel."""
    if not results:
        return

    processed_frame = frame.iloc[:len(results)].reset_index(drop=True)
    details = pd.concat(
        [processed_frame, pd.DataFrame(results)],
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
        "mean_score": [
            pd.to_numeric(details[column], errors="coerce").mean()
            for column in metric_columns
        ],
    })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        details.to_excel(writer, sheet_name="results", index=False)
        summary.to_excel(writer, sheet_name="summary", index=False)


async def main():
    print(f"File đầu vào : {INPUT_CSV}")
    print(f"File kết quả : {OUTPUT_XLSX}")

    required_env = (
        "EVAL_USERNAME",
        "EVAL_PASSWORD",
        "OPENAI_API_KEY",
    )
    missing = [name for name in required_env if not os.getenv(name)]
    if missing:
        raise EnvironmentError(
            "Thiếu biến môi trường: " + ", ".join(missing)
        )

    if not INPUT_CSV.is_file():
        raise FileNotFoundError(f"Không tìm thấy CSV: {INPUT_CSV}")

    frame = pd.read_csv(
        INPUT_CSV,
        encoding="utf-8-sig",
        keep_default_na=False,
    )
    if not {"question", "ground_truth"}.issubset(frame.columns):
        raise ValueError("CSV cần có hai cột bắt buộc: question,ground_truth.")
    if frame.empty:
        raise ValueError("CSV không có dữ liệu.")

    openai_client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    llm = llm_factory(
        RAGAS_MODEL,
        client=openai_client,
        max_tokens=4096,
    )
    embeddings = OpenAIRagasEmbeddings(
        client=openai_client,
        model=RAGAS_EMBEDDING_MODEL,
    )
    metrics = {
        "faithfulness": Faithfulness(llm=llm),
        "answer_relevancy": AnswerRelevancy(
            llm=llm,
            embeddings=embeddings,
        ),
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
            row_number = index + 2
            question = str(row["question"]).strip()
            reference = str(row["ground_truth"]).strip()

            if not question or not reference:
                raise ValueError(
                    f"Dòng CSV {row_number} thiếu question hoặc ground_truth."
                )

            print(f"[{index + 1}/{len(frame)}] Đang xử lý câu hỏi…")
            try:
                answer, contexts, candidate, fields, field_source = ask_chatbot(
                    api,
                    csrf_token,
                    question,
                    row,
                    row_number,
                )

                scores = await score_sample(
                    question,
                    reference,
                    answer,
                    contexts,
                    metrics,
                )

                results.append({
                    "selected_procedure": candidate.get("name", ""),
                    "procedure_id": candidate.get("id", ""),
                    "selected_fields": ";".join(fields),
                    "field_source": field_source,
                    "response": answer,
                    "retrieved_contexts": json.dumps(
                        contexts,
                        ensure_ascii=False,
                    ),
                    **scores,
                    "error": "",
                })

                save_results_excel(frame, results, OUTPUT_XLSX)

                print(
                    f"  Faithfulness={scores['faithfulness']:.3f}, "
                    f"Answer Relevancy={scores['answer_relevancy']:.3f}, "
                    f"Context Recall={scores['context_recall']:.3f}, "
                    f"Context Precision={scores['context_precision']:.3f} "
                    f"(Đã lưu {len(results)}/{len(frame)} dòng)"
                )

            except Exception as exc:
                results.append({
                    "selected_procedure": "",
                    "procedure_id": "",
                    "selected_fields": "",
                    "field_source": "",
                    "response": "",
                    "retrieved_contexts": "[]",
                    "faithfulness": None,
                    "answer_relevancy": None,
                    "context_recall": None,
                    "context_precision": None,
                    "error": str(exc),
                })
                save_results_excel(frame, results, OUTPUT_XLSX)
                print(
                    f"  [LỖI DÒNG {row_number}] {exc} "
                    f"(Đã lưu {len(results)}/{len(frame)} dòng và tiếp tục câu kế tiếp)"
                )

    finally:
        api.close()
        await openai_client.close()

    print(f"Hoàn tất! Đã lưu toàn bộ kết quả tại: {OUTPUT_XLSX}")


if __name__ == "__main__":
    asyncio.run(main())