# CSV Import

## Initial Seed

The seed script reads the supplied cleaned CSV, trims strings, infers field definitions using only Text, Number, Date, Category, and True/False, creates category options, and creates records with identifiers such as `JHR-0001`.

It preserves:

- blank as no value
- `NM` as a literal category where configured
- `No` as explicit absence
- `None` or `none` as distinct literal values

It does not silently split combined country or antibiotic values.

Dataset-specific overrides keep `Year` and `Country` as Text. Yes/No/NM fields remain Category because `NM` is a real third value, not missing data.

The seed also creates the initial group structure: Patient Demographics, General, Antibiotics Given, Steroids Given, and Type of Deterioration. Demographic, antibiotic, steroid, and `tod_` fields are assigned to those groups during inference; all other fields default to General.

The seed creates descriptions for every group, field definition, and category option. Known dataset fields receive domain-specific descriptions where the meaning is clear. Ambiguous metadata receives a `TODO:` placeholder so `/api/metadata/description-status` can flag it for manual review before any future AI-assisted extraction workflow is enabled.

## Future Interactive Import

The v1 UI includes a scaffold for a safer import workflow. The intended workflow is:

1. Select CSV.
2. Preview headers.
3. Map columns to existing metadata fields or ignore columns.
4. Preview parsed data.
5. Validate all rows.
6. Show row and field-specific errors.
7. Import transactionally.
8. Reject duplicate record identifiers when an identifier column is mapped.

Ordinary imports should not create new fields unless the user explicitly enters a field-creation workflow. Any new metadata created through that workflow must include non-empty descriptions.
