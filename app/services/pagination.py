"""6E: bendras puslapiavimas (25 įrašai puslapyje) visiems sąrašams.

Puslapio numeris iš URL niekada nepasitikimas: neteisingas ar neigiamas -> 1, per didelis ->
paskutinis puslapis. Įrašai imami DB užklausoje su LIMIT / OFFSET; bendras skaičius
skaičiuojamas su tomis pačiomis sąlygomis kaip puslapis.
"""

from dataclasses import dataclass, field, replace
from urllib.parse import urlencode

PAGE_SIZE = 25


def parse_page(value: str | int | None) -> int:
    try:
        page = int(str(value).strip())
    except (TypeError, ValueError):
        return 1
    return page if page >= 1 else 1


@dataclass(frozen=True)
class Page:
    total: int
    page: int
    pages: int
    items: list = field(default_factory=list)

    @classmethod
    def build(cls, total: int, page: int | str | None) -> "Page":
        pages = max(1, -(-total // PAGE_SIZE))
        return cls(total=total, page=min(parse_page(page), pages), pages=pages)

    @property
    def offset(self) -> int:
        return (self.page - 1) * PAGE_SIZE

    @property
    def first_index(self) -> int:
        return self.offset + 1 if self.total else 0

    @property
    def last_index(self) -> int:
        return min(self.offset + PAGE_SIZE, self.total)

    def with_items(self, items: list) -> "Page":
        return replace(self, items=list(items))


def page_url(path: str, params: dict[str, object], page: int) -> str:
    """URL su išsaugotais filtrais / rikiavimu; tuščios reikšmės praleidžiamos, 1 puslapis – be `page`."""
    query = {key: value for key, value in params.items() if value not in ("", None) and key != "page"}
    if page > 1:
        query["page"] = page
    return path + ("?" + urlencode(query) if query else "")
