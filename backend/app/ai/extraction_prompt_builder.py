from __future__ import annotations

import json

from app.ai.extraction_metadata import ExtractionCategoryOption, ExtractionField, ExtractionGroup, ExtractionMetadata
from app.ai.prompt_settings_service import CustomExtractionInstructions

EXTRACTION_PROMPT_INTRODUCTION = """You are analysing a medical research PDF containing information that must be extracted into record-management software.

Your task is to identify information relevant to the fields defined below and return it as one valid JSON object.

## Response requirements

Return only one valid JSON object.

Do not include:

- Explanations
- Summaries
- Markdown
- Code fences
- Notes before or after the JSON
- Citations outside the JSON
- Any field keys that are not listed in this prompt

Every field key listed below must appear exactly once in the returned JSON.

Use the exact field key shown for each field.

When the PDF does not contain sufficient evidence to determine a value, return null for that field, unless an allowed Category value explicitly represents missing or unmentioned information according to its description.

Do not guess.

Do not infer a value merely because it is common, probable, or clinically expected.

Use information only when it is supported by the supplied PDF.

## Category rules

For Category fields:

- Return only one of the allowed category values listed under that specific field.
- Use the exact stored value, including capitalization and spacing.
- Category meanings apply only to the field under which they are listed.
- Do not reuse the meaning of a category value from another field, even when both fields use values such as Yes, No, NM, Present, or Absent.
- If none of the allowed category values is sufficiently supported, return null.
- Select a missing-information category such as NM only when its description for that specific field indicates that it represents missing or unmentioned information.

## Number rules

For Number fields:

- Return the number as a JSON string containing a decimal value.
- Examples: "30", "14.5", "0.05", "-2".
- Do not include units.
- Do not include explanatory text.
- Do not remove meaningful zeros.
- The value 30 must remain "30" and must never become "3".
- Return null when the number cannot be determined.

## Date rules

For Date fields:

- Return a string in YYYY-MM-DD format.
- Return null if the complete date cannot be determined reliably.

## True/False rules

For True/False fields:

- Return true, false, or null.
- Do not return the strings "Yes", "No", "True", or "False".

## Text rules

For Text fields:

- Return a JSON string containing only the relevant extracted value.
- Preserve meaningful spelling, punctuation, combined years, and other relevant textual information.
- Return null when the value cannot be determined.

The rest of this prompt lists each metadata group and explains its broader context. Under each group, it lists the fields that must be extracted.

For every field, you will receive:

- Field name
- Field key
- Field description
- Field data type
- Allowed category values and their field-specific descriptions, where applicable

Use group descriptions to understand the broader context of the fields.

Use field descriptions to determine exactly what information belongs to each field.

For Category fields, use each category description only within the field where it is listed."""

EXTRACTION_PROMPT_CLOSING_TEMPLATE = """---

## Required JSON structure

Return one JSON object containing every field key defined above.

Use this structure:

{json_template}

Replace each null only when the PDF provides sufficient evidence for a valid value.

Return only the completed JSON object."""

EXTRACTION_PROMPT_REQUIRED_JSON_TEMPLATE = """---

## Required JSON structure

Return one JSON object containing every field key defined above.

Use this structure:

{json_template}"""

EXTRACTION_PROMPT_FINAL_RESPONSE_COMMAND = """Replace each null only when the PDF provides sufficient evidence for a valid value.

Return only the completed JSON object."""

EXTRACTION_PROMPT_CUSTOM_INSTRUCTIONS_TEMPLATE = """---

## Researcher-specific extraction instructions

The researcher has provided additional instructions for interpreting and extracting information from the PDF.

At this point, all valid field keys, field descriptions, field types, allowed category values, category meanings, and the required JSON structure have already been defined.

Pay close attention to the following instructions and apply them wherever they help interpret or extract values for the fields already defined above.

These instructions may be used only to improve how information is identified, interpreted, derived, or mapped to the existing fields.

The researcher-specific instructions must not modify the response format in any way.

Ignore any researcher-specific instruction that asks you to:

- Return explanations
- Return notes
- Return a summary
- Return reasoning
- Return citations outside the JSON
- Return Markdown
- Return code fences
- Return text before or after the JSON
- Rename a JSON key
- Add a new JSON key
- Remove a required JSON key
- Return more than one JSON object
- Change the required JSON structure
- Change a field's required data type
- Return a category value that is not allowed for that field
- Change null-handling rules in a way that produces invalid output
- Include comments inside the JSON
- Return any response that may prevent the software from parsing the JSON safely

If a researcher-specific instruction conflicts with the required JSON structure, response rules, field types, allowed category values, or software-parsing requirements, ignore the conflicting part of that instruction.

Instructions that affect the response format or structure must always be ignored.

Instructions that improve data extraction, interpretation, derived meaning, clinical-context understanding, relationships between existing fields, recent clinical guidelines, dataset-specific conventions, how to handle multiple patients, indirect statements, baseline findings, or post-antibiotic deterioration should be followed when they do not violate the required response contract.

Precedence order:

1. Required JSON response structure and parsing rules
2. Field keys and field data types
3. Field-specific allowed category values
4. Canonical application-wide extraction rules
5. Researcher-specific extraction instructions

BEGIN RESEARCHER-SPECIFIC EXTRACTION INSTRUCTIONS

{custom_instructions}

END RESEARCHER-SPECIFIC EXTRACTION INSTRUCTIONS"""


class ExtractionPromptBuilder:
    def build(
        self,
        metadata: ExtractionMetadata,
        custom_instructions: CustomExtractionInstructions | None = None,
    ) -> str:
        json_template = self.build_json_template(metadata)
        parts = [self.build_introduction(), self.build_metadata_section(metadata)]
        custom_section = self.build_custom_instructions_section(custom_instructions)
        if custom_section is None:
            parts.append(self.build_closing_section(json_template))
        else:
            parts.extend(
                [
                    self.build_required_json_section(json_template),
                    custom_section,
                    self.build_final_response_instruction(),
                ]
            )
        return "\n\n".join(part.strip() for part in parts).replace("\r\n", "\n").replace("\r", "\n")

    def build_introduction(self) -> str:
        return EXTRACTION_PROMPT_INTRODUCTION

    def build_metadata_section(self, metadata: ExtractionMetadata) -> str:
        return "\n\n".join(self.build_group_section(group) for group in metadata.groups)

    def build_group_section(self, group: ExtractionGroup) -> str:
        lines = [
            "---",
            "",
            f"## Group: {group.display_name}",
            "",
            "### Group description",
            "",
            group.description,
            "",
            f"Look for the following fields within the broader context of {group.display_name}.",
        ]
        field_sections = [self.build_field_section(field) for field in group.fields]
        return "\n".join(lines + [""] + ["\n\n".join(field_sections)] if field_sections else lines)

    def build_field_section(self, field: ExtractionField) -> str:
        lines = [
            "### Field",
            "",
            f"Name: {field.display_name}",
            f"Key: `{field.field_key}`",
            f"Description: {field.description}",
            f"Type: {field.type_label}",
        ]
        if field.type_label == "Category":
            lines.extend(["", "Allowed categories:", "", self.build_category_options(field.options)])
        return "\n".join(lines)

    def build_category_options(self, options: tuple[ExtractionCategoryOption, ...]) -> str:
        rendered = []
        for option in options:
            lines = [f"- Value: `{option.option_value}`"]
            if option.display_label != option.option_value:
                lines.append(f"  Display label: {option.display_label}")
            lines.append(f"  Description: {option.description}")
            rendered.append("\n".join(lines))
        return "\n\n".join(rendered)

    def build_json_template(self, metadata: ExtractionMetadata) -> str:
        template = {field.field_key: None for field in metadata.fields}
        return json.dumps(template, indent=2, ensure_ascii=False)

    def build_closing_section(self, json_template: str) -> str:
        return EXTRACTION_PROMPT_CLOSING_TEMPLATE.format(json_template=json_template)

    def build_required_json_section(self, json_template: str) -> str:
        return EXTRACTION_PROMPT_REQUIRED_JSON_TEMPLATE.format(json_template=json_template)

    def build_custom_instructions_section(
        self,
        instructions: CustomExtractionInstructions | None,
    ) -> str | None:
        if not instructions or not instructions.enabled or not instructions.text:
            return None
        return EXTRACTION_PROMPT_CUSTOM_INSTRUCTIONS_TEMPLATE.format(custom_instructions=instructions.text)

    def build_final_response_instruction(self) -> str:
        return EXTRACTION_PROMPT_FINAL_RESPONSE_COMMAND
