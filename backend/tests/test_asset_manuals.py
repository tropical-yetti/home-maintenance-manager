from fastapi.testclient import TestClient

from app import storage
from app.main import app

client = TestClient(app)

PDF_BYTES = b"%PDF-1.4 fake pdf content for tests"


def _make_asset(name="Vacuum cleaner"):
    return client.post("/api/assets", json={"name": name}).json()


def _stored_files():
    return set(storage.UPLOADS_DIR.glob("*.pdf"))


def test_upload_download_and_replace_manual():
    asset = _make_asset()

    upload = client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("manual-v1.pdf", PDF_BYTES, "application/pdf")},
    )
    assert upload.status_code == 200
    body = upload.json()
    assert body["instruction_manual_original_name"] == "manual-v1.pdf"
    assert body["service_manual_original_name"] is None

    download = client.get(f"/api/assets/{asset['id']}/manuals/instruction")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content == PDF_BYTES

    before_replace = _stored_files()

    # Replacing it should serve the new content and leave no orphaned file behind.
    new_bytes = b"%PDF-1.4 replaced content"
    replace = client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("manual-v2.pdf", new_bytes, "application/pdf")},
    )
    assert replace.status_code == 200
    assert replace.json()["instruction_manual_original_name"] == "manual-v2.pdf"

    download_again = client.get(f"/api/assets/{asset['id']}/manuals/instruction")
    assert download_again.content == new_bytes

    after_replace = _stored_files()
    assert len(after_replace) == len(before_replace)  # old file removed, one new file added


def test_download_disposition_defaults_to_inline_and_can_force_attachment():
    asset = _make_asset()
    client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("manual.pdf", PDF_BYTES, "application/pdf")},
    )

    default = client.get(f"/api/assets/{asset['id']}/manuals/instruction")
    assert default.headers["content-disposition"].startswith("inline")

    forced_download = client.get(
        f"/api/assets/{asset['id']}/manuals/instruction",
        params={"disposition": "attachment"},
    )
    assert forced_download.headers["content-disposition"].startswith("attachment")


def test_instruction_and_service_manuals_are_independent():
    asset = _make_asset()

    client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("instructions.pdf", PDF_BYTES, "application/pdf")},
    )
    response = client.post(
        f"/api/assets/{asset['id']}/manuals/service",
        files={"file": ("service.pdf", PDF_BYTES, "application/pdf")},
    )
    body = response.json()
    assert body["instruction_manual_original_name"] == "instructions.pdf"
    assert body["service_manual_original_name"] == "service.pdf"


def test_upload_rejects_non_pdf():
    asset = _make_asset()

    response = client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("manual.txt", b"not a pdf", "text/plain")},
    )
    assert response.status_code == 400


def test_upload_rejects_oversized_file(monkeypatch):
    asset = _make_asset()
    monkeypatch.setattr("app.routers.assets.MAX_MANUAL_SIZE_BYTES", 10)

    response = client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("manual.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 400


def test_upload_for_missing_asset_is_404():
    response = client.post(
        "/api/assets/999999/manuals/instruction",
        files={"file": ("manual.pdf", PDF_BYTES, "application/pdf")},
    )
    assert response.status_code == 404


def test_download_without_upload_is_404():
    asset = _make_asset()
    response = client.get(f"/api/assets/{asset['id']}/manuals/service")
    assert response.status_code == 404


def test_delete_manual():
    asset = _make_asset()
    client.post(
        f"/api/assets/{asset['id']}/manuals/service",
        files={"file": ("manual.pdf", PDF_BYTES, "application/pdf")},
    )

    response = client.delete(f"/api/assets/{asset['id']}/manuals/service")
    assert response.status_code == 200
    assert response.json()["service_manual_original_name"] is None

    assert client.get(f"/api/assets/{asset['id']}/manuals/service").status_code == 404


def test_deleting_asset_removes_its_manual_files_from_disk():
    asset = _make_asset()
    before_upload = _stored_files()

    client.post(
        f"/api/assets/{asset['id']}/manuals/instruction",
        files={"file": ("manual.pdf", PDF_BYTES, "application/pdf")},
    )
    new_files = _stored_files() - before_upload
    assert len(new_files) == 1
    stored_file = next(iter(new_files))
    assert stored_file.exists()

    client.delete(f"/api/assets/{asset['id']}")

    assert not stored_file.exists()
