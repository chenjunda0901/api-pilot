"""format_parsers 的 Apifox 深层结构解析测试：requestCollection、测试用例集、目录树遍历。"""

from app.services.format_parsers import (
    _parse_apifox_request_collection,
    _parse_apifox_test_cases,
    _parse_apifox_testcase_apis,
    _walk_apifox_collection,
)


def test_request_collection_parsing():
    col = {
        "items": [
            {
                "name": "直接请求",
                "id": "r1",
                "request": {
                    "url": "https://api.example.com/a/b?x=1",
                    "method": "post",
                    "headers": [{"name": "X-A", "value": "1"}],
                    "requestBody": {"mode": "raw", "raw": "{}"},
                },
            },
            {"name": "相对路径", "url": "/only-path", "method": "get"},
            "garbage",
        ]
    }
    apis = _parse_apifox_request_collection(col)
    assert len(apis) == 2
    assert apis[0]["method"] == "POST"
    assert apis[0]["path"] == "/a/b?x=1"
    assert apis[0]["source"] == "requestCollection"
    assert apis[1]["path"] == "/only-path"
    assert _parse_apifox_request_collection(None) == []
    assert _parse_apifox_request_collection({"items": "nope"}) == []


def test_test_cases_walking():
    data = {
        "apiTestCaseCollection": [
            {
                "name": "分组",
                "items": [
                    {
                        "name": "用例组",
                        "children": [
                            {
                                "name": "单接口用例",
                                "apiId": "api-1",
                                "request": {"params": [], "headers": []},
                                "response": {"statusCode": 200},
                                "assertions": [
                                    {"type": "statusCode", "expected": 200}
                                ],
                            },
                            {
                                "name": "场景用例",
                                "steps": [{"bindId": "api-2"}, {"bindId": "api-3"}],
                            },
                        ],
                    }
                ],
            }
        ]
    }
    cases = _parse_apifox_test_cases(data)
    assert len(cases) == 2
    names = [c["name"] for c in cases]
    assert any("单接口用例" in n for n in names)
    assert _parse_apifox_test_cases({}) == []


def test_testcase_apis_extraction():
    col = {
        "items": [
            {"name": "用例A", "apiId": "api-9", "api": {"method": "get", "path": "/nine"}},
        ]
    }
    apis = _parse_apifox_testcase_apis(col)
    assert isinstance(apis, list)
    assert _parse_apifox_testcase_apis(None) == []


def test_walk_apifox_collection_tree():
    root = {
        "name": "根目录",
        "items": [
            {
                "name": "子目录",
                "items": [
                    {
                        "name": "接口一",
                        "api": {"method": "get", "path": "/one", "parameters": {}, "requestBody": {}},
                    }
                ],
            },
            {
                "name": "接口二",
                "api": {"method": "post", "path": "/two", "parameters": {}, "requestBody": {}},
            },
        ],
    }
    categories, apis = [], []
    _walk_apifox_collection(root, None, 0, categories, apis)
    assert len(apis) == 2
    assert {a["path"] for a in apis} == {"/one", "/two"}
    assert len(categories) >= 1
