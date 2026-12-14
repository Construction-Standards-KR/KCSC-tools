# KCSC CLI · MCP

[건설기준 공개 아카이브](https://github.com/Construction-Standards-KR/KCSC)의 KDS·KCS 책자, 개정판, 절 본문, 색인어와 참조관계를 조회합니다. CLI와 로컬 MCP는 같은 Python 모듈을 사용합니다. 저장소를 복제하거나 KCSC·바른·GitHub API 키를 준비할 필요가 없습니다.

## CLI

Python 3.10 이상이 필요합니다. GitHub에서 직접 설치할 수 있습니다.

```sh
pipx install 'git+https://github.com/Construction-Standards-KR/KCSC-tools.git@v0.1.0'
kcsc search 냉간성형강 --family KDS --archived-only
kcsc revisions KDS413030
kcsc show KDS413030 --revision 2022-10-11 --section 4.4.3.1 --children
kcsc keywords KDS413030 --ruleunit KDS413030_04040301_01_03
kcsc references KDS413030 --ruleunit KDS413030_04040301_01_03
kcsc diff KDS413030 2022-10-11 latest
```

`search`는 책자명·코드 검색입니다. `show`는 Markdown을, `show --json`은 Markdown과 판본 정보를 함께 출력합니다. `--section`은 표시된 절 번호이고, `--ruleunit`은 색인어·참조관계 조회에 사용하는 룰유닛 코드입니다. 같은 절 번호가 반복되면 자동으로 첫 항목을 고르지 않으며, `--occurrence`를 지정할 수 있습니다. 목록은 `--offset`·`--limit`으로 이어서 조회합니다. `references`는 확정 연결(`edges`)과 미해결 인용(`unresolved`)을 구분하며, 두 목록의 다음 위치는 각각 `next_offset`으로 표시합니다.

## MCP

로컬 stdio MCP를 지원하는 클라이언트에 다음 설정을 등록합니다. `uvx`가 설치되어 있어야 합니다.

```json
{
  "mcpServers": {
    "kcsc": {
      "command": "uvx",
      "args": ["--from", "kcsc-tools[mcp] @ git+https://github.com/Construction-Standards-KR/KCSC-tools.git@v0.1.0", "kcsc-mcp"]
    }
  }
}
```

`search_standards`, `list_revisions`, `get_standard`, `get_keywords`, `get_references`를 제공합니다. 긴 본문은 `truncated: true`로 표시되며 더 좁은 절을 다시 지정할 수 있습니다. 원격 MCP 주소나 PyPI 패키지는 제공하지 않습니다.

## 데이터 범위

- `latest`는 **최신 보관판**입니다. KCSC가 현재 제공하는 판본이나 법적 적용일을 보장하지 않습니다. 날짜를 지정했는데 본문이 보관되지 않았으면 오류로 알려주며 다른 판본으로 대신하지 않습니다.
- 본문·색인어·참조관계는 판본별 아카이브의 SHA-256과 대조합니다. 그림·식 이미지는 공개 아카이브의 원본 파일에 연결합니다. 설계·시공에 적용하기 전에는 `source_url`로 연결된 KCSC 원문과 적용 판본을 확인하세요.
- 이 저장소의 코드만 MIT 라이선스를 따릅니다. 건설기준 원문과 그림의 권리 조건을 바꾸지 않습니다.

## 개발

```sh
python -m pip install -e '.[mcp]'
python -m unittest discover -s tests -v
```
