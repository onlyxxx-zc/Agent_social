from app.services.ark_embeddings import multimodal_text_payload, parse_embedding


def test_text_is_wrapped_for_multimodal_endpoint():
    payload = multimodal_text_payload("doubao-embedding-vision-251215", "产品名：马克杯")
    assert payload["model"] == "doubao-embedding-vision-251215"
    assert payload["input"] == [{"type": "text", "text": "产品名：马克杯"}]


def test_parse_embedding_from_data_object():
    vector = parse_embedding({"data": {"embedding": [0.1, 0.2], "object": "embedding"}})
    assert vector == [0.1, 0.2]
