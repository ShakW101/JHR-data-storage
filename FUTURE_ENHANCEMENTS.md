# Future Enhancements

- Authentication and roles: add users, sessions, and role checks around metadata changes.
- Computed fields and calculated bins: add metadata for expressions and dependency tracking.
- Multiple PDFs per record: replace `records.pdf_path` with a `record_files` table.
- Managed PDF library folder: copy selected files into a configured directory with checksum tracking.
- Cloud deployment: introduce object storage and managed PostgreSQL.
- PDF text extraction: background jobs can extract text without changing the record EAV model.
- Analytical dashboards: build read models or materialized views from metadata-defined values.
- Field dependencies and conditional visibility: add metadata rules evaluated by frontend and backend.
- Richer validation rules: add regex, units, cross-field rules, and effective-date metadata.
- Record relationships: add relationship metadata and join tables for linked cases or publications.
