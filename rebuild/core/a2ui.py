"""화면 조각을 A2UI v1.0 형식으로 만든다. AI가 화면을 만들지 않고, 정해진 자료로 프로그램이 조립한다(답변 시간이 늘지 않게).

컴포넌트는 id로 이어진 평평한 목록이고 "root"에서 시작한다. 기본 카탈로그의 Text·Row·Column·Card·Divider·Button을 쓰고,
기본 카탈로그에 없는 Formula(수식), Table(표), AppLink(공식 스토어의 앱 화면 열기)만 자체 카탈로그로 더했다. 그리는 쪽은 app/customer.html의 drawView다.
Button의 event 이름이 "say"면 화면이 context.text를 고객 말로 보내고, 나머지는 /api/pick으로 보낸다.
"""
import uuid

CATALOG = "https://finbridge.local/catalogs/loan/v1"   # 기본 카탈로그 + Formula, Table, AppLink. 이름표일 뿐 받아 오는 주소가 아니다


class View:
    def __init__(self):
        self.parts: list[dict] = []

    def add(self, component: str, **props) -> str:
        cid = f"{component.lower()}_{len(self.parts) + 1}"
        self.parts.append({"id": cid, "component": component, **{k: v for k, v in props.items() if v is not None}})
        return cid

    def text(self, s: str, variant: str = "body") -> str:
        return self.add("Text", text=s, variant=variant)

    def column(self, *children: str) -> str:
        return self.add("Column", children=list(children))

    def row(self, *children: str) -> str:
        return self.add("Row", children=list(children))

    def card(self, *children: str) -> str:
        return self.add("Card", child=self.column(*children))

    def button(self, label: str, name: str, variant: str = "default", **context) -> str:
        return self.add("Button", child=self.text(label), variant=variant, action={"event": {"name": name, "context": context}})

    def table(self, head: list[str], rows: list[list[str]], title: str | None = None) -> str:
        return self.add("Table", head=head, rows=rows, title=title)

    def formula(self, result: str, parts: list, note: str | None = None, op: str = "×") -> str:
        """parts: op로 잇는 항. 글자 또는 {"top", "bottom"}(분수)."""
        return self.add("Formula", result=result, parts=parts, note=note, op=op)

    def app_link(self, name: str, ios: str, android: str) -> str:
        """ios·android는 스토어 번호다. 주소는 그리는 쪽이 공식 스토어 주소에 붙여 만든다(다른 주소로 갈 수 없게)."""
        return self.add("AppLink", name=name, ios=ios, android=android)

    def done(self, *children: str) -> dict:
        self.parts.append({"id": "root", "component": "Column", "children": list(children)})
        return {"version": "1.0", "createSurface": {"surfaceId": f"s{uuid.uuid4().hex[:10]}", "catalogId": CATALOG, "components": self.parts}}
