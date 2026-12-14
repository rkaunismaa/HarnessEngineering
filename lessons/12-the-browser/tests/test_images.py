"""Images in tool results: how they reach the model, the request log and the context estimate."""
import json

from agent.context import IMAGE_TOKEN_ESTIMATE, compact, estimate_tokens, trim_old_tool_results
from agent.log import RequestLog, read_log
from agent.loop import IMAGES_INTRO, Agent
from agent.tools.registry import Image, Tool, ToolOutput, ToolRegistry
from testing.fake_model import FakeClient, call, reply

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 100


def shot_registry():
    reg = ToolRegistry()
    reg.register(Tool("shot", "Take a screenshot.", {"type": "object", "properties": {}},
                      lambda: ToolOutput("Screenshot taken.",
                                         [Image(JPEG, "image/jpeg", "screenshot of /, 1280x720")]),
                      read_only=True))
    return reg


def image_parts(message):
    content = message.get("content")
    return [p for p in content if p.get("type") == "image_url"] if isinstance(content, list) else []


def test_tool_output_images_follow_tool_messages():
    client = FakeClient([reply(tool_calls=[call("shot", {})]), reply(content="I see it.")])
    Agent(client, "m", shot_registry()).run("look")
    sent = client.requests[1]["messages"]
    tool_msg, images_msg = sent[-2], sent[-1]
    assert tool_msg["role"] == "tool" and tool_msg["content"] == "Screenshot taken."
    assert images_msg["role"] == "user"
    assert images_msg["content"][0]["type"] == "text"
    assert images_msg["content"][0]["text"].startswith(IMAGES_INTRO)
    assert "screenshot of /, 1280x720" in images_msg["content"][0]["text"]
    [part] = image_parts(images_msg)
    assert part["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_no_images_no_extra_message():
    reg = ToolRegistry()
    reg.register(Tool("echo", "Echo.", {"type": "object", "properties": {}}, lambda: "hi",
                      read_only=True))
    client = FakeClient([reply(tool_calls=[call("echo", {})]), reply(content="done")])
    Agent(client, "m", reg).run("go")
    assert client.requests[1]["messages"][-1]["role"] == "tool"


def test_dispatch_still_returns_text():
    assert shot_registry().dispatch("shot", "{}") == "Screenshot taken."


def test_dispatch_output_keeps_images():
    out = shot_registry().dispatch_output("shot", "{}")
    assert out.text == "Screenshot taken." and out.images[0].data == JPEG


def test_estimate_counts_image_as_fixed_cost():
    big = "data:image/jpeg;base64," + "A" * 400_000
    messages = [{"role": "user", "content": [
        {"type": "text", "text": "hi"}, {"type": "image_url", "image_url": {"url": big}}]}]
    assert IMAGE_TOKEN_ESTIMATE <= estimate_tokens(messages) <= IMAGE_TOKEN_ESTIMATE + 100


def _history_with_image():
    url = "data:image/jpeg;base64,AAAA"
    return [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "shot", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "Screenshot taken."},
        {"role": "user", "content": [{"type": "text", "text": IMAGES_INTRO + "\n1. old shot"},
                                     {"type": "image_url", "image_url": {"url": url}}]},
    ] + [{"role": "assistant", "content": f"step {i}"} for i in range(8)] + [
        {"role": "user", "content": [{"type": "text", "text": IMAGES_INTRO + "\n1. new shot"},
                                     {"type": "image_url", "image_url": {"url": url}}]},
    ]


def test_old_images_trimmed_to_note():
    messages = _history_with_image()
    trimmed = trim_old_tool_results(messages, keep_recent=6)
    old, new = trimmed[4], trimmed[-1]
    assert image_parts(old) == []
    assert any("old image removed" in p.get("text", "") for p in old["content"])
    assert "old shot" in old["content"][0]["text"]  # the note stays
    assert len(image_parts(new)) == 1
    assert len(image_parts(messages[4])) == 1  # the input is not modified


def test_compact_with_image_message_first_in_tail():
    messages = _history_with_image()
    client = FakeClient([reply(content="SUMMARY")])
    out = compact(messages, client, "m", keep_recent=1)
    first_kept = out[1]
    assert first_kept["role"] == "user" and isinstance(first_kept["content"], list)
    assert "SUMMARY" in first_kept["content"][0]["text"]
    assert len(image_parts(first_kept)) == 1
    transcript = client.requests[0]["messages"][1]["content"]
    assert "[image]" in transcript and "base64" not in transcript


def test_log_stores_images_once(tmp_path):
    log = RequestLog(tmp_path / "run.jsonl")
    client = FakeClient([reply(tool_calls=[call("shot", {})]),
                         reply(tool_calls=[call("shot", {"x": 1})]),  # bad args: no image
                         reply(content="done")])
    Agent(client, "m", shot_registry(), log=log).run("look")
    files = list((tmp_path / "run.jsonl.images").iterdir())
    assert len(files) == 1 and files[0].read_bytes() == JPEG
    text = (tmp_path / "run.jsonl").read_text()
    assert "base64" not in text
    assert f"image:run.jsonl.images/{files[0].name}" in text
    assert len(read_log(tmp_path / "run.jsonl")) == 3


def test_no_extra_keys_sent():
    client = FakeClient([reply(tool_calls=[call("shot", {})]), reply(content="ok")])
    Agent(client, "m", shot_registry()).run("look")
    for part in client.requests[1]["messages"][-1]["content"]:
        assert set(part) <= {"type", "text", "image_url"}
