from fastapi.testclient import TestClient

from app import storage
from app.main import app

client = TestClient(app)

PDF_BYTES = b"%PDF-1.4 fake pdf content for tests"
JPEG_BYTES = b"\xff\xd8\xff\xe0 fake jpeg content for tests"


def _make_work_order():
    asset = client.post("/api/assets", json={"name": "Car", "category": "vehicle"}).json()
    return client.post(
        "/api/work-orders",
        json={
            "asset_id": asset["id"],
            "work_type": "corrective",
            "performed_at": "2026-01-01",
            "description": "Flat tire repaired",
        },
    ).json()


def _stored_files():
    return set(storage.UPLOADS_DIR.glob("*"))


def test_upload_download_and_replace_pdf_receipt():
    work_order = _make_work_order()

    upload = client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt-v1.pdf", PDF_BYTES, "application/pdf")},
    )
    assert upload.status_code == 200
    assert upload.json()["receipt_original_name"] == "receipt-v1.pdf"

    download = client.get(f"/api/work-orders/{work_order['id']}/receipt")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content == PDF_BYTES

    before_replace = _stored_files()

    new_bytes = b"%PDF-1.4 replaced content"
    replace = client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt-v2.pdf", new_bytes, "application/pdf")},
    )
    assert replace.status_code == 200
    assert replace.json()["receipt_original_name"] == "receipt-v2.pdf"

    download_again = client.get(f"/api/work-orders/{work_order['id']}/receipt")
    assert download_again.content == new_bytes

    after_replace = _stored_files()
    assert len(after_replace) == len(before_replace)  # old file removed, one new file added


def test_upload_accepts_jpeg_photo_receipt():
    work_order = _make_work_order()

    upload = client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt.jpg", JPEG_BYTES, "image/jpeg")},
    )
    assert upload.status_code == 200

    download = client.get(f"/api/work-orders/{work_order['id']}/receipt")
    assert download.status_code == 200
    assert download.headers["content-type"] == "image/jpeg"
    assert download.content == JPEG_BYTES


def test_download_disposition_defaults_to_inline_and_can_force_attachment():
    work_order = _make_work_order()
    client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt.pdf", PDF_BYTES, "application/pdf")},
    )

    default = client.get(f"/api/work-orders/{work_order['id']}/receipt")
    assert default.headers["content-disposition"].startswith("inline")

    forced_download = client.get(
        f"/api/work-orders/{work_order['id']}/receipt",
        params={"disposition": "attachment"},
    )
    assert forced_download.headers["content-disposition"].startswith("attachment")


def test_upload_rejects_unsupported_content_type():
    work_order = _make_work_order()

    response = client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt.txt", b"not a receipt", "text/plain")},
    )
    assert response.status_code == 400


def test_upload_rejects_oversized_file(monkeypatch):
    work_order = _make_work_order()
    monkeypatch.setattr("app.routers.work_orders.MAX_RECEIPT_SIZE_BYTES", 10)

    response = client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 400


def test_upload_for_missing_work_order_is_404():
    response = client.post(
        "/api/work-orders/999999/receipt",
        files={"file": ("receipt.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 404


def test_download_without_upload_is_404():
    work_order = _make_work_order()
    response = client.get(f"/api/work-orders/{work_order['id']}/receipt")
    assert response.status_code == 404


def test_delete_receipt():
    work_order = _make_work_order()
    client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt.pdf", PDF_BYTES, "application/pdf")},
    )

    response = client.delete(f"/api/work-orders/{work_order['id']}/receipt")
    assert response.status_code == 200
    assert response.json()["receipt_original_name"] is None

    assert client.get(f"/api/work-orders/{work_order['id']}/receipt").status_code == 404


def test_deleting_work_order_removes_its_receipt_file_from_disk():
    work_order = _make_work_order()
    before_upload = _stored_files()

    client.post(
        f"/api/work-orders/{work_order['id']}/receipt",
        files={"file": ("receipt.pdf", PDF_BYTES, "application/pdf")},
    )
    new_files = _stored_files() - before_upload
    assert len(new_files) == 1
    stored_file = next(iter(new_files))
    assert stored_file.exists()

    client.delete(f"/api/work-orders/{work_order['id']}")

    assert not stored_file.exists()
