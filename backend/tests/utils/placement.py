import json

from fastapi.testclient import TestClient

from app.core.config import settings


def submit_with_schedule(
    client: TestClient, headers: dict[str, str], placement: dict
) -> str:
    placement_id = placement["id"]
    url = f"{settings.API_V1_STR}/quotations/placements/{placement_id}"
    response = client.post(
        f"{settings.API_V1_STR}/documents/upload",
        headers=headers,
        files={"file": ("schedule.pdf", b"%PDF-1.4 schedule", "application/pdf")},
        data={
            "entity_type": "Client",
            "entity_id": placement["client_id"],
            "document_type": "policy_schedule",
            "metadata_json": json.dumps({"placement_id": placement_id}),
        },
    )
    assert response.status_code == 200
    doc_id = response.json()["id"]
    assert (
        client.post(
            f"{url}/confirm",
            headers=headers,
            json={"carrier_confirmation_document_id": doc_id},
        ).status_code
        == 422
    )
    assert client.post(f"{url}/submit", headers=headers).status_code == 200
    assert client.post(f"{url}/confirm", headers=headers, json={}).status_code == 422
    return doc_id
