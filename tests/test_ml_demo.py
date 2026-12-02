from tests.conftest import register_user


def test_ml_demo_page_and_prediction(client):
    register_user(client, "ML Tester", "ml@example.com", "Bengaluru")

    res_get = client.get("/ml-demo")
    assert res_get.status_code == 200
    assert b"Academic demonstration using synthetic data" in res_get.data
    assert b"Test Accuracy" in res_get.data

    res_post = client.post(
        "/ml-demo",
        data={
            "request_urgency": "Urgent",
            "distance_band": "Near",
            "stated_availability": "Available",
            "previous_response_count_band": "High",
            "request_time_band": "Evening",
        },
        follow_redirects=True,
    )
    assert res_post.status_code == 200
    assert b"Predicted Illustrative Class" in res_post.data
    assert b"Yes" in res_post.data
