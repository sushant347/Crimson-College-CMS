"""
Generic upload endpoints.

routers/uploads.py used to carry its own weaker copy of the validation in
utils/storage.py (no magic-byte check, no confined-destination assertion). It
now delegates to save_upload directly — the same function lost_found.py uses
— so these tests mirror TestLostFoundUploads to prove the consolidation
actually inherits the stronger checks rather than just moving the old ones.
"""

import pytest


class TestImageUpload:
    def test_a_real_png_is_stored_under_a_uuid(self, client, users, png_bytes):
        response = client.post("/api/uploads/image", headers=users["student"],
                               files={"file": ("photo.png", png_bytes(), "image/png")})
        assert response.status_code == 200
        url = response.json()["url"]
        assert url.startswith("/static/images/")
        assert "photo" not in url

    @pytest.mark.security
    def test_path_traversal_in_the_filename_is_neutralised(self, client, users, png_bytes):
        response = client.post(
            "/api/uploads/image", headers=users["student"],
            files={"file": ("../../../etc/passwd.png", png_bytes(), "image/png")},
        )
        assert response.status_code == 200
        assert ".." not in response.json()["url"]

    @pytest.mark.security
    def test_content_masquerading_as_an_image_is_rejected(self, client, users):
        """A .png whose bytes say MZ is an executable, whatever the name claims."""
        response = client.post(
            "/api/uploads/image", headers=users["student"],
            files={"file": ("evil.png", b"MZ\x90\x00" + b"\x00" * 200, "image/png")},
        )
        assert response.status_code == 400

    @pytest.mark.security
    def test_svg_is_rejected_as_a_stored_xss_vector(self, client, users):
        response = client.post(
            "/api/uploads/image", headers=users["student"],
            files={"file": ("x.svg", b"<svg onload=alert(1)>", "image/svg+xml")},
        )
        assert response.status_code == 400

    def test_unauthenticated_upload_is_rejected(self, client, png_bytes):
        response = client.post("/api/uploads/image",
                               files={"file": ("photo.png", png_bytes(), "image/png")})
        assert response.status_code == 401


class TestDocumentUpload:
    def test_a_pdf_is_stored_under_a_uuid(self, client, users):
        response = client.post(
            "/api/uploads/document", headers=users["student"],
            files={"file": ("assignment.pdf", b"%PDF-1.4\n%mock pdf content", "application/pdf")},
        )
        assert response.status_code == 200
        url = response.json()["url"]
        assert url.startswith("/api/uploads/documents/")
        assert "assignment" not in url

        filename = url.rsplit("/", 1)[-1]
        download = client.get(f"/api/uploads/documents/{filename}", headers=users["student"])
        assert download.status_code == 200
        assert download.content.startswith(b"%PDF")

    @pytest.mark.security
    def test_document_download_requires_authentication(self, client, users):
        upload = client.post(
            "/api/uploads/document", headers=users["student"],
            files={"file": ("assignment.pdf", b"%PDF-1.4\ncontent", "application/pdf")},
        )
        filename = upload.json()["url"].rsplit("/", 1)[-1]
        response = client.get(f"/api/uploads/documents/{filename}")
        assert response.status_code == 401

    @pytest.mark.security
    def test_an_executable_disguised_as_a_document_is_rejected_by_extension(self, client, users):
        response = client.post(
            "/api/uploads/document", headers=users["student"],
            files={"file": ("payload.exe", b"MZ\x90\x00" + b"\x00" * 200,
                            "application/octet-stream")},
        )
        assert response.status_code == 400
