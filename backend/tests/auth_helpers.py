from app.core.security import create_access_token


def auth_headers(user_id: int, username: str, role: str) -> dict[str, str]:
    token = create_access_token({
        "sub": username,
        "user_id": user_id,
        "role": role,
    })
    return {"Authorization": f"Bearer {token}"}


ELDER_HEADERS = auth_headers(1, "ong_ba", "ELDER")
CAREGIVER_HEADERS = auth_headers(2, "anh_nam", "CAREGIVER")
UNLINKED_CAREGIVER_HEADERS = auth_headers(7, "test_caregiver_7", "CAREGIVER")
