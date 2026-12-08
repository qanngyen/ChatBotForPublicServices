import json
import unittest
from io import BytesIO
from unittest.mock import patch

from app import create_app
from models import Chunk, Document, Draft, Procedure, db
from services.auth import create_user
from services.rag.answer import remap_citations


class CitationTest(unittest.TestCase):
    def test_remaps_per_field_numbers_and_deduplicates_adjacent_citations(self):
        sources = {}
        first = [{"citation": 1, "chunk_id": "a"}, {"citation": 2, "chunk_id": "b"},
                 {"citation": 3, "chunk_id": "unused"}]
        second = [{"citation": 1, "chunk_id": "c"}, {"citation": 2, "chunk_id": "a"}]
        self.assertEqual(remap_citations("Ý đầu [số 2] [2, 1]. Ý sau [1].", first, sources),
                         "Ý đầu [1] [2]. Ý sau [2].")
        self.assertEqual(remap_citations("Thông tin [1] [số 2] [1].", second, sources),
                         "Thông tin [3] [2].")
        self.assertEqual([(key, item["citation"]) for key, item in sources.items()],
                         [("b", 1), ("a", 2), ("c", 3)])
        self.assertIsNone(remap_citations("Nguồn ngoài trường [3].", second, sources))


class RagFlowTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                               "COLAB_URL": "https://example.test", "COLAB_API_KEY": "test"})
        with self.app.app_context():
            create_user("staff", "123", "Staff", "staff")
            create_user("citizen", "123", "Citizen")
            db.session.commit()
        self.staff, self.staff_headers = self.login("staff")
        self.citizen, self.citizen_headers = self.login("citizen")

    def login(self, username):
        client = self.app.test_client()
        response = client.post("/api/auth/login", json={"username": username, "password": "123"})
        self.assertEqual(response.status_code, 200)
        return client, {"X-CSRF-Token": response.json["csrf_token"]}

    def seed_procedure(self, name, *, source_ids=(), **extra):
        with self.app.app_context():
            procedure = Procedure(name=name, code="P-TEST", source_ids=list(source_ids), fields={
                "status": "active", "aliases": [], "documents": [], "steps": [], "requirements": [], **extra,
            })
            db.session.add(procedure)
            db.session.commit()
            return procedure.id

    def test_management_is_removed_and_chat_can_read_existing_procedures(self):
        procedure_id = self.seed_procedure("Cấp lại giấy phép X", fee="100.000 đồng")
        url = f"/api/procedures/{procedure_id}"
        self.assertEqual(self.staff.post("/api/procedures", headers=self.staff_headers, json={}).status_code, 405)
        for path in (url, f"{url}/sources", f"{url}/extract-knowledge", "/api/procedure-drafts"):
            self.assertEqual(self.staff.get(path).status_code, 404)
        self.assertEqual(self.staff.post(f"{url}/extract-knowledge", headers=self.staff_headers, json={}).status_code, 404)
        listing = self.citizen.get("/api/procedures")
        self.assertEqual([row["id"] for row in listing.json["procedures"]], [procedure_id])
        summary = self.citizen.get(f"{url}/summary")
        self.assertEqual(summary.json["summary"]["fee"]["text"], "100.000 đồng")


    def test_chat_ranks_by_private_procedure_chunks_before_catalog_terms(self):
        question = "Tự nguyện hiến đất để mở đường"
        with self.app.app_context():
            document = Document(title="Nguồn", filename="source.txt", text="", file=b"",
                                metadata_fields={"status": "active"})
            for position, content, vector in [(0, "Chuyển giao quyền sử dụng đất.", [1, 0]),
                                               (1, "Thủ tục thông thường.", [0, 1])]:
                document.chunks.append(Chunk(position=position, content=content, contextual_description="",
                                             scope="procedure", vector=vector))
            db.session.add(document)
            db.session.flush()
            relevant, unrelated = document.chunks
            match = Procedure(name="Đăng ký biến động", code="P1", fields={
                "status": "active", "_knowledge": {"chunks": {relevant.id: "procedure"}},
            })
            other = Procedure(name="Đất hiến", code="P2", fields={
                "status": "active", "_knowledge": {"chunks": {unrelated.id: "procedure", relevant.id: "shared"}},
            })
            db.session.add_all([match, other])
            db.session.commit()
            expected = match.id

        def model(path, payload):
            if path == "/embed":
                self.assertEqual(payload["texts"], [question])
                return {"vectors": [[1, 0]]}
            options = json.loads(payload["data"])["procedures"]
            self.assertEqual(options[0]["id"], expected)
            self.assertEqual(options[0]["excerpt"], "Chuyển giao quyền sử dụng đất.")
            self.assertEqual(options[1]["excerpt"], "")
            return {"text": json.dumps({"candidates": [{"id": expected, "case": "Đăng ký biến động."}],
                                        "clarification": None})}

        with patch("services.rag.remote.call", side_effect=model):
            response = self.citizen.post("/api/chat", headers=self.citizen_headers, json={"message": question})
        self.assertEqual(response.status_code, 200)
        event = json.loads(response.get_data(as_text=True).splitlines()[0].removeprefix("data: "))
        self.assertEqual(event["answer_data"]["pending_intent"]["candidates"][0]["id"], expected)

    def test_upload_knowledge_draft_approval_and_scoped_chat(self):
        name = "Cấp lại giấy phép X"
        creation = self.staff.post("/api/manage/procedures", headers=self.staff_headers,
                                   json={"name": name, "description": "Xin cấp lại giấy phép đã mất."})
        self.assertEqual(creation.status_code, 201, creation.json)
        procedure_id = creation.json["procedure"]["id"]
        base = f"/api/manage/procedures/{procedure_id}"
        self.assertEqual(self.citizen.get("/api/manage/documents").status_code, 403)
        self.assertEqual(self.staff.post(f"{base}/draft", headers=self.staff_headers, json={}).status_code, 409)
        calls, embeddings, embedding_requests, chat_fields = [], [], [], []
        original_question = name + " mất bao lâu?"
        def model(path, payload):
            if path == "/embed":
                embeddings.extend(payload["texts"])
                embedding_requests.append(payload["texts"])
                return {"vectors": [[1.0, 2.0] for _ in payload["texts"]]}
            data = json.loads(payload["data"])
            if "procedures" in data:
                self.assertEqual(data["question"], original_question)
                candidate = next(item for item in data["procedures"] if item["name"] == name)
                return {"text": json.dumps({"candidates": [{"id": "unknown-id", "case": "Ngoài danh mục"},
                                                           {"id": candidate["id"], "case": "Xin cấp giấy phép."}],
                                            "clarification": None})}
            if "extracted_fields" in data:
                calls.append("process_description")
                self.assertEqual(set(data), {"extracted_fields"})
                self.assertEqual(data["extracted_fields"]["Lệ phí, mức thu, điều kiện miễn giảm và thời điểm nộp nếu có"],
                                 "100.000 đồng")
                return {"text": '{"value":"Bước 1. Nộp hồ sơ."}'}
            self.assertFalse(any("99 ngày" in source["content"] for source in data["sources"]))
            if "field" in data:
                calls.append(data["field"])
                self.assertIn(name, payload["instruction"])
                source = next(item for item in data["sources"] if "5 ngày" in item["content"])
                self.assertTrue(any("Mẫu kê khai" in item["content"] for item in data["sources"]))
                if len(calls) == 1:
                    return {"text": "Nội dung Qwen trả bằng văn bản thường."}
                if len(calls) == 2:
                    return {"text": ""}
                if len(calls) == 3:
                    return {"text": '{"value":"100.000 đồng","chunk_ids":['}
                return {"text": json.dumps({"value": "5 ngày", "chunk_ids": [
                    source["chunk_id"], "outside-the-prompt", source["chunk_id"],
                ]})}
            self.assertEqual(data["question"], original_question)
            self.assertEqual(data["details"], "Nộp trực tiếp")
            self.assertEqual(payload["max_tokens"], 4096)
            chat_fields.append(data["requested_field"])
            return {"text": "See source [1]."}

        with patch("services.rag.remote.call", side_effect=model):
            def upload(title, text):
                reply = self.staff.post("/api/manage/documents", headers=self.staff_headers,
                                        data={"title": title, "file": (BytesIO(text.encode()), "source.txt")})
                self.assertEqual(reply.status_code, 201, reply.json)
                return reply.json["document"]["id"]
            other = upload("Quyết định 55/2026/QĐ-UBND", "Phụ lục I\nMẫu số 02. Mẫu kê khai.")
            doc_id = upload("Văn bản thủ tục", "Điều 1. Cấp lại giấy phép X\n"
                            "1. Thời hạn 5 ngày. Nộp Mẫu số 02 tại Phụ lục I của Quyết định 55/2026/QĐ-UBND.\n"
                            "Điều 2. Cấp mới giấy phép X\n1. Thời hạn 99 ngày.")
            built = self.staff.post(f"{base}/knowledge", headers=self.staff_headers, json={})
            self.assertEqual(built.status_code, 200, built.json)
            self.assertGreater(built.json["knowledge"]["shared"], 0)
            detail = self.staff.get(f"/api/manage/documents/{doc_id}").json["document"]
            self.assertEqual(detail["procedures"][0]["id"], procedure_id)
            self.assertEqual(detail["references"][0]["document"]["id"], other)
            for index in range(7):
                previous_embeddings = len(embeddings)
                response = self.staff.post(f"{base}/draft", headers=self.staff_headers, json={"completed": index})
                self.assertEqual(response.status_code, 200, response.json)
                self.assertEqual(response.json["draft"]["completed"], index + 1)
                if index == 6:
                    self.assertEqual(len(embeddings), previous_embeddings)
            self.assertEqual(len(calls), 7)
            draft = response.json["draft"]
            self.assertEqual(draft["values"]["process_description"], "Bước 1. Nộp hồ sơ.")
            self.assertNotIn("process_description", draft["field_warnings"])
            self.assertEqual(draft["values"]["applicable_subjects"], "Nội dung Qwen trả bằng văn bản thường.")
            self.assertEqual(draft["field_warnings"]["applicable_subjects"], "invalid_format")
            self.assertIsNone(draft["values"]["prerequisites"])
            self.assertEqual(draft["field_warnings"]["prerequisites"], "empty")
            self.assertEqual(draft["values"]["fee"], "100.000 đồng")
            self.assertIsNone(self.staff.get(base).json["procedure"].get("processing_time"))
            approved = self.staff.post(f"{base}/draft/{draft['id']}/approve", headers=self.staff_headers, json={})
            self.assertEqual(approved.status_code, 200, approved.json)
            self.assertEqual(approved.json["procedure"]["processing_time"], "5 ngày")
            links = approved.json["procedure"]["field_sources"]["processing_time"]
            self.assertEqual(len(links), 1)
            self.assertNotIn("quote", links[0])
            summary = self.citizen.get(f"/api/procedures/{procedure_id}/summary").json["summary"]
            self.assertEqual(summary["processing_time"]["text"], "5 ngày")
            self.assertTrue(summary["processing_time"]["citations"])
            restarted = self.staff.post(f"{base}/draft", headers=self.staff_headers, json={"completed": 0})
            self.assertEqual(restarted.status_code, 200, restarted.json)
            count = len(calls)
            skipped = self.staff.post(f"{base}/draft", headers=self.staff_headers, json={"completed": 1, "skip": True})
            self.assertEqual(skipped.status_code, 200, skipped.json)
            partial = skipped.json["draft"]
            self.assertEqual(partial["completed"], 2)
            self.assertEqual(partial["field_warnings"]["prerequisites"], "skipped")
            self.assertNotIn("prerequisites", partial["values"])
            self.assertEqual(len(calls), count)
            approved = self.staff.post(f"{base}/draft/{partial['id']}/approve", headers=self.staff_headers,
                                       json={"allow_partial": True})
            self.assertEqual(approved.status_code, 200, approved.json)
            self.assertEqual(approved.json["procedure"]["processing_time"], "5 ngày")
            chat = self.citizen.post("/api/chat", headers=self.citizen_headers,
                                     json={"message": original_question})
            self.assertEqual(chat.status_code, 200)
            proposed = json.loads(chat.get_data(as_text=True).splitlines()[0].removeprefix("data: "))
            self.assertEqual(proposed["sources"], [])
            intent = proposed["answer_data"]["pending_intent"]
            self.assertIsNone(intent["procedure_id"])
            self.assertEqual(intent["candidates"], [
                {"id": procedure_id, "name": name, "case": "Xin cấp giấy phép."},
            ])
            self.assertEqual(intent["fields"], ["processing_time"])
            self.assertEqual(intent["details"], "")
            confirmation = {"message": "Xác nhận nội dung tra cứu.", "intent_action": "confirm",
                            "conversation_id": proposed["conversation_id"], "proposal_id": proposed["message_id"],
                            "procedure_id": procedure_id, "fields": ["receiving_agency", "fee"],
                            "details": "Nộp trực tiếp"}
            self.assertEqual(self.citizen.post("/api/chat", headers=self.citizen_headers,
                                              json={**confirmation, "proposal_id": proposed["message_id"] - 1}).status_code, 409)
            before_chat_embeddings = len(embedding_requests)
            chat = self.citizen.post("/api/chat", headers=self.citizen_headers, json=confirmation, buffered=True)
            self.assertEqual(self.citizen.post("/api/chat", headers=self.citizen_headers,
                                              json=confirmation).status_code, 409)
        self.assertEqual(chat.status_code, 200)
        frames = [json.loads(line.removeprefix("data: ")) for line in chat.get_data(as_text=True).splitlines()
                  if line.startswith("data: ") and line != "data: [DONE]"]
        event = frames[-1]
        self.assertTrue(event["saved"])
        self.assertEqual(event["answer_data"]["confirmed_intent"]["details"], "Nộp trực tiếp")
        self.assertEqual(event["answer_data"]["confirmed_intent"]["question"], original_question)
        self.assertEqual(len(chat_fields), 2)
        self.assertIn("Cơ quan nhận hồ sơ", chat_fields[0])
        self.assertIn("Lệ phí", chat_fields[1])
        [first], [second] = embedding_requests[before_chat_embeddings:]
        self.assertIn(chat_fields[0], first)
        self.assertNotIn(chat_fields[1], first)
        self.assertIn(chat_fields[1], second)
        self.assertNotIn(chat_fields[0], second)
        source = event["sources"][0]
        self.assertIn(source["document_id"], {doc_id, other})
        excerpt = self.citizen.get(f"/api/sources/{source['chunk_id']}/preview")
        self.assertEqual(excerpt.status_code, 200)
        self.assertEqual(excerpt.json["highlight"], source["content"])
        file = self.citizen.get(source["source_url"])
        self.assertEqual(file.status_code, 200)
        self.assertTrue(file.data)
        pending = self.staff.post(f"{base}/draft", headers=self.staff_headers, json={"completed": 0, "skip": True})
        draft_id = pending.json["draft"]["id"]
        self.assertEqual(self.citizen.delete(base, headers=self.citizen_headers).status_code, 403)
        self.assertEqual(self.staff.delete(base, headers=self.staff_headers).status_code, 204)
        self.assertEqual(self.staff.get(base).status_code, 404)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Draft, draft_id))
        self.assertEqual(self.citizen.get(source["source_url"]).status_code, 200)
        self.assertEqual(self.citizen.get(f"/api/conversations/{event['conversation_id']}").status_code, 200)
