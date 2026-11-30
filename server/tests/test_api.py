import pytest


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


@pytest.mark.parametrize("message", [
    "校园奖学金如何评定", "图书馆借书能续借吗", "宿舍报修怎么申请",
    "考试成绩怎样复核", "学生证遗失怎么办", "图书馆研讨间如何预约",
])
def test_chat_policy_answers_with_citations(client, message):
    result = client.post("/api/chat", json={"message": message}).json()
    assert result["citations"]
    assert result["tool"] == "search_campus_policy"
    assert result["answer"]


@pytest.mark.parametrize("message", ["这是某外星文明的制度吗", "unicorn quantum telescope"])
def test_chat_unsupported_questions_refuse(client, message):
    result = client.post("/api/chat", json={"message": message}).json()
    assert result["citations"] == []
    assert "没有找到" in result["answer"]


def test_chat_schedule_requires_student_id(client):
    result = client.post("/api/chat", json={"message": "查询我的星期一课表"}).json()
    assert "需要先填写" in result["answer"]


def test_chat_schedule_routes_to_tool(client):
    result = client.post("/api/chat", json={"message": "查询星期一课表", "student_id": "demo-001"}).json()
    assert result["tool"] == "query_course_schedule"
    assert result["data"]["items"][0]["title"] == "数据素养"


def test_chat_classrooms_asks_for_missing_interval(client):
    result = client.post("/api/chat", json={"message": "帮我找空教室"}).json()
    assert "请提供日期" in result["answer"]


@pytest.mark.parametrize("body", [
    {}, {"message": ""}, {"message": "hi", "student_id": "private id"}, {"message": "ok", "unexpected": 1},
])
def test_chat_validates_request(body, client):
    assert client.post("/api/chat", json=body).status_code == 422


def test_community_tag_filter(client):
    assert len(client.get("/api/community/posts?tag=校园生活").json()["items"]) == 1
    assert client.get("/api/community/posts?tag=课程").json()["items"] == []


def test_community_create_like_and_comment(client):
    created = client.post("/api/community/posts", json={
        "student_id": "demo-001", "title": "学习小组招募",
        "body": "欢迎分享复习计划。", "tags": ["学习", "课程"],
    })
    assert created.status_code == 201
    post_id = created.json()["item"]["id"]
    liked = client.post(f"/api/community/posts/{post_id}/like", json={"student_id": "demo-002"})
    assert liked.json()["item"]["likes"] == 1
    liked_again = client.post(f"/api/community/posts/{post_id}/like", json={"student_id": "demo-002"})
    assert liked_again.json()["item"]["likes"] == 1
    comment = client.post(f"/api/community/posts/{post_id}/comments", json={
        "student_id": "demo-003", "body": "我想加入！",
    })
    assert comment.status_code == 201
    assert comment.json()["item"]["comments"][0]["body"] == "我想加入！"


@pytest.mark.parametrize("bad_text", [
    "联系方式 name@example.invalid",
    "call +1 (212) 555-0199",
    "一起代写论文",
    "博彩引流",
    "仇恨辱骂",
])
def test_community_moderates_contact_and_sensitive_content(client, bad_text):
    response = client.post("/api/community/posts", json={
        "student_id": "demo-001", "title": "校园话题", "body": bad_text, "tags": ["分享"],
    })
    assert response.status_code == 422


@pytest.mark.parametrize("bad_text", ["my.name@example.invalid", "call 12345678901", "人身攻击"])
def test_comment_moderation(bad_text, client):
    response = client.post("/api/community/posts/1/comments",
                           json={"student_id": "demo-001", "body": bad_text})
    assert response.status_code == 422


def test_missing_community_post_returns_404(client):
    assert client.post("/api/community/posts/999/like", json={"student_id": "demo"}).status_code == 404


def test_cors_has_explicit_local_dev_origins(client):
    response = client.options("/api/health", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET",
    })
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    denied = client.options("/api/health", headers={
        "Origin": "https://untrusted.invalid", "Access-Control-Request-Method": "GET",
    })
    assert "access-control-allow-origin" not in denied.headers
