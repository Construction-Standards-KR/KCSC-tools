# KCSC CLI·MCP

[공개 건설기준 아카이브](https://github.com/Construction-Standards-KR/KCSC)에서 KDS·KCS 책자와 판본, 절 본문, 색인어와 참조관계를 조회합니다. CLI와 로컬 MCP가 같은 조회 모듈을 사용하므로 아카이브를 복제하거나 KCSC·바른·GitHub API 키를 설정할 필요가 없습니다.

## CLI

Python 3.10 이상이 필요합니다. [PyPI의 `kcsc-tools`](https://pypi.org/project/kcsc-tools/)를 `pip`로 설치합니다.

```sh
python -m pip install kcsc-tools
kcsc search "냉간성형강" --family KDS --archived-only
kcsc show KDS413030 --revision 2022-10-11 --section 4.4.3.1
```

| 명령 | 용도 |
| --- | --- |
| `kcsc search` | 책자명이나 코드 검색. 본문 전체 검색은 아닙니다. |
| `kcsc revisions KDS413030` | 개정 이력과 각 판본의 본문 보관 여부 확인 |
| `kcsc show` | 책자 또는 표시된 절 번호로 Markdown 조회. 하위 절은 `--children`, 판본 정보와 함께 출력하려면 `--json` 사용 |
| `kcsc keywords KDS413030 --ruleunit KDS413030_04040301_01_03` | 지정 룰유닛의 색인어 확인 |
| `kcsc references KDS413030 --ruleunit KDS413030_04040301_01_03` | 연결된 참조(`edges`)와 미해결 인용(`unresolved`) 확인 |
| `kcsc diff` | 같은 책자의 두 보관판 비교. `kcsc diff --help`에서 인수 확인 |

`--section`은 원문에 표시된 절 번호, `--ruleunit`은 색인어·참조관계에 쓰는 룰유닛 코드입니다. 절 번호가 여러 번 나오면 `--occurrence`로 구분합니다. 검색·색인어·참조관계 목록은 `--offset`과 `--limit`으로 이어서 조회할 수 있습니다.

## MCP

`uvx`가 설치된 환경에서 로컬 stdio MCP를 지원하는 클라이언트에 등록합니다.

```json
{
  "mcpServers": {
    "kcsc": {
      "command": "uvx",
      "args": ["--from", "kcsc-tools[mcp]", "kcsc-mcp"]
    }
  }
}
```

`pip`로 MCP 서버를 설치하려면 `python -m pip install 'kcsc-tools[mcp]'`를 실행한 뒤 MCP 클라이언트의 실행 명령에 `kcsc-mcp`를 지정합니다.

등록 후 `search_standards`, `list_revisions`, `get_standard`, `get_keywords`, `get_references`를 사용할 수 있습니다. 긴 본문은 `truncated: true`로 표시되므로 절을 지정해 다시 조회하세요.

`kcsc show`와 `get_standard`는 아카이브의 판본 Markdown을 조회합니다. 본문에 반영된 LaTeX는 Markdown으로 전달하며, 화면에서 수식으로 표시되는지는 사용하는 뷰어나 MCP 클라이언트에 따라 달라집니다.

`get_standard`는 HTML 표가 포함된 Markdown과 함께 응답 본문에 나온 그림·이미지 수식을 기본 4개까지 PNG로 첨부합니다. `image_limit`으로 한 번에 최대 8개를 요청할 수 있습니다. 이미지 입력을 지원하는 MCP 클라이언트와 모델에서 그림을 읽을 수 있습니다. 같은 절에서 그림을 더 보려면 응답의 `images.next_offset`을 다음 호출의 `image_offset`에 넣으세요. `image_limit=0`이면 텍스트만 반환합니다.

## 조회 범위와 개발

`latest`는 공식 현행판이 아니라 **최신 보관판**입니다. 요청한 판본이 없으면 다른 판본으로 대체하지 않습니다. 조회한 본문·색인어·참조관계는 판본별 SHA-256과 대조하며, 실제 적용 여부는 `source_url`이 가리키는 KCSC 원문에서 확인하세요.

```sh
python -m pip install -e '.[mcp]'
python -m unittest discover -s tests -v
```

[MIT 라이선스](LICENSE)는 이 도구 코드에 적용됩니다. 아카이브의 건설기준 원문과 그림의 권리 조건은 바꾸지 않습니다.
