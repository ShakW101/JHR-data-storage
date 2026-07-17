from __future__ import annotations

import json

from app.ai.extraction_metadata import ExtractionCategoryOption, ExtractionField, ExtractionGroup, ExtractionMetadata
from app.ai.prompt_settings_service import CustomExtractionInstructions

CANONICAL_PROMPT_FORMAT_VERSION = 2

EXTRACTION_PROMPT_INTRODUCTION = """You are analysing a medical research PDF containing information that must be extracted into record-management software.

Your task is to identify all clearly distinct patients or clinical cases described in the supplied PDF, extract information relevant to the fields defined below for each case, and return the results as one valid JSON object.

A PDF may contain zero, one, or multiple patients or cases.

## Identifying separate cases

Determine the number of clearly distinct patients or clinical cases described in the PDF.

Create a separate case object for each clearly distinct patient, person, participant, case report, or individually described clinical case.

Do not merge clearly distinct patients into one case object.

Do not split one patient into multiple case objects merely because the PDF describes:

- Multiple clinical events
- Multiple antibiotics
- Several stages of illness
- Several time points
- Baseline findings followed by deterioration
- More than one hospital admission
- Different sections of the source discussing the same person

When it is uncertain whether information refers to one patient or several patients, use the smallest number of cases clearly supported by the PDF.

Do not invent patients or cases.

Order the returned case objects according to the order in which the patients or cases are first clearly introduced in the PDF.

If no identifiable patient or usable clinical case is present, return a number_of_cases value of 0 and an empty cases array.

## Response requirements

Return only one valid JSON object.

The top-level JSON object must contain exactly these two keys:

- number_of_cases
- cases

number_of_cases must be a non-negative integer representing the exact number of distinct patient or case objects returned.

cases must be a JSON array.

The number of objects inside cases must exactly equal number_of_cases.

If number_of_cases is 0, cases must be an empty array.

If number_of_cases is 1 or greater, every item inside cases must be one complete JSON object containing every field key defined in this prompt.

Do not include:

- Explanations
- Summaries
- Markdown
- Code fences
- Notes before or after the JSON
- Citations outside the JSON
- Additional top-level keys
- Any field keys inside a case object that are not listed in this prompt

Every field key listed below must appear exactly once inside every case object.

Use the exact field key shown for each field.

When the PDF does not contain sufficient evidence to determine a value for a particular case, return null for that field in that case, unless an allowed Category value explicitly represents missing or unmentioned information according to its description.

Do not copy information from one patient into another patient's case object.

Do not guess.

Do not infer a value merely because it is common, probable, or clinically expected.

Use information only when it is supported by the supplied PDF and clearly belongs to the relevant patient or case.

## Category rules

For Category fields:

- Return only one of the allowed category values listed under that specific field.
- Use the exact stored value, including capitalization and spacing.
- Category meanings apply only to the field under which they are listed.
- Do not reuse the meaning of a category value from another field, even when both fields use values such as Yes, No, NM, Present, or Absent.
- If none of the allowed category values is sufficiently supported for the relevant case, return null.
- Select a missing-information category such as NM only when its description for that specific field indicates that it represents missing or unmentioned information.

## Number rules

For Number fields:

- Return the number as a JSON string containing a decimal value.
- Examples: "30", "14.5", "0.05", "-2".
- Do not include units.
- Do not include explanatory text.
- Do not remove meaningful zeros.
- The value 30 must remain "30" and must never become "3".
- Return null when the number cannot be determined for the relevant case.

The top-level number_of_cases value is the only integer number returned as a JSON number rather than a string.

## Date rules

For Date fields:

- Return a string in YYYY-MM-DD format.
- Return null if the complete date cannot be determined reliably for the relevant case.

## True/False rules

For True/False fields:

- Return true, false, or null.
- Do not return the strings "Yes", "No", "True", or "False".

## Text rules

For Text fields:

- Return a JSON string containing only the relevant extracted value.
- Preserve meaningful spelling, punctuation, combined years, and other relevant textual information.
- Return null when the value cannot be determined for the relevant case.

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

Return one wrapper JSON object containing exactly number_of_cases and cases.

Use this structure:

{json_template}

For every identified case, replace each null only when the PDF provides sufficient evidence for a valid value belonging to that case.

Ensure that number_of_cases exactly equals the number of objects in cases.

Return only the completed JSON object."""

EXTRACTION_PROMPT_REQUIRED_JSON_TEMPLATE = """---

## Required JSON structure

Return one wrapper JSON object containing exactly number_of_cases and cases.

Use this structure:

{json_template}"""

EXTRACTION_PROMPT_FINAL_RESPONSE_COMMAND = """For every identified case, replace each null only when the PDF provides sufficient evidence for a valid value belonging to that case.

Ensure that number_of_cases exactly equals the number of objects in cases.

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
- Remove number_of_cases
- Remove cases
- Return a flat top-level field object instead of the required wrapper
- Add extra wrapper keys
- Make number_of_cases different from the number of objects in cases
- Merge clearly distinct patients into one case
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
        case_template = {field.field_key: None for field in metadata.fields}
        template = {"number_of_cases": 1, "cases": [case_template]}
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
