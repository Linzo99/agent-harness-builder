from pydantic import BaseModel, Field


class Button(BaseModel):
    id: str = Field(description="Unique button ID / callback data")
    title: str = Field(description="Button label text (max 20 chars)")


class MessageBody(BaseModel):
    type: str = Field("text", description="Content type: text, image, video, or document")
    text: str = Field("", description="Message text (used when type is text)")
    url: str = Field("", description="Media URL (used when type is image, video, or document)")


class ListRow(BaseModel):
    id: str = Field(description="Unique row ID / callback data")
    title: str = Field(description="Row label text")
    description: str = Field("", description="Optional row description")


class ListSection(BaseModel):
    title: str = Field(description="Section heading")
    rows: list[ListRow]


class ProductSectionInput(BaseModel):
    title: str = Field(max_length=24, description="Section title")
    skus: list[str] = Field(description="Product SKUs in this section")
