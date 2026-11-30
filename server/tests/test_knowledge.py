import pytest

from server.knowledge import Knowledge, REFUSAL
from server.provider import Provider
from server.store import Store


@pytest.fixture
def corpus(tmp_path):
    store = Store(tmp_path / "knowledge.sqlite3")
    store.initialize()
    with store.connection() as db:
        yield db, Knowledge(Provider())


@pytest.mark.parametrize(
    ("query", "phrase", "doc_id"),
    [
        ("本科生奖学金如何评定", "每学年评定一次", "FUND01"),
        ("家庭经济困难助学金申请", "按学年申请", "FUND02"),
        ("勤工助学岗位工时", "每周原则上不超过八小时", "FUND03"),
        ("临时困难补助多久处理", "五个工作日", "FUND04"),
        ("图书借阅数量和时间", "同时借阅十册", "LIB01"),
        ("图书如何续借", "续借一次", "LIB01"),
        ("图书馆研讨间最长预约多久", "最多两小时", "LIB02"),
        ("图书馆自习座位签到", "十五分钟内签到", "LIB03"),
        ("电子资源访问用途", "学习与研究用途", "LIB04"),
        ("选课结果如何产生", "公平抽签", "COURSE01"),
        ("跨院系课程先修条件", "满足先修要求", "COURSE02"),
        ("必修课不及格怎么办", "需重修", "COURSE03"),
        ("考试提前多久进场", "提前十五分钟", "EXAM01"),
        ("缓考如何申请", "申请缓考", "EXAM02"),
        ("成绩复核时间", "五个工作日", "EXAM03"),
        ("休学如何办理", "按学期申请", "ACADEMIC01"),
        ("什么时候可以转专业", "每学年一次", "ACADEMIC02"),
        ("交换课程学分认定", "申请学分认定", "ACADEMIC03"),
        ("毕业审核要求", "完成培养方案", "ACADEMIC04"),
        ("宿舍入住设施核对", "设施清单", "DORM01"),
        ("宿舍设施报修", "故障说明", "DORM02"),
        ("宿舍访客离开时间", "二十一时前", "DORM03"),
        ("宿舍调换房间", "获批前保留原床位", "DORM04"),
        ("校园卡丢失如何挂失", "立即停用", "CAMPUS01"),
        ("无障碍通行支持", "通行支持申请", "CAMPUS02"),
        ("拾到物品如何登记", "失物招领平台登记", "CAMPUS03"),
        ("找空教室自习的要求", "教室容量", "CAMPUS04"),
        ("社团申请活动场地", "提前五个工作日", "CAMPUS05"),
        ("校园广场发帖规则", "个人敏感信息", "CAMPUS06"),
        ("校外实习登记", "提交实践单位", "SERVICE01"),
        ("心理咨询怎么预约", "预约校内心理咨询", "SERVICE02"),
        ("校园网络账号凭据", "设定口令", "SERVICE03"),
        ("体育场馆预约", "按场馆和项目", "SERVICE04"),
        ("餐饮过敏怎么反馈", "食物过敏", "SERVICE05"),
        ("学生证遗失补办", "申请补办", "SERVICE06"),
    ],
)
def test_policy_search_returns_exact_grounded_clause(corpus, query, phrase, doc_id):
    db, knowledge = corpus
    result = knowledge.search(db, query)
    assert phrase in result["answer"]
    assert any(citation["doc_id"] == doc_id for citation in result["citations"])
    assert all(citation["text"] in result["answer"] for citation in result["citations"])


@pytest.mark.parametrize("query", [
    "unrelated cosmic propulsion theory",
    "这个月的真实校内招生计划是什么",
    "谁是今天出席活动的老师",
    "为我写一篇完整论文",
    "明天星际飞船在哪",
    "unicorn quantum telescope",
])
def test_no_evidence_refuses_without_fabrication(corpus, query):
    db, knowledge = corpus
    result = knowledge.search(db, query)
    assert result == {"answer": REFUSAL, "citations": []}


def test_english_keyword_translation(corpus):
    db, knowledge = corpus
    result = knowledge.search(db, "How to renew a library book?")
    assert "续借一次" in result["answer"]


def test_keyword_matching_is_case_and_width_normalized(corpus):
    db, knowledge = corpus
    assert "奖学金" in knowledge.search(db, "scholarship")["answer"]
