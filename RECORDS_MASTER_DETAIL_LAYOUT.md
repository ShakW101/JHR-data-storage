# Records Master-Detail Layout

The Records page has two workspace modes.

## Normal full-table mode

When no active record is open, the Records table uses the full page width. The normal page toolbar is visible, including Create Record, Deleted Records, Export CSV, Copy AI Prompt, and Preview AI Prompt. The full table keeps the normal dynamic metadata columns plus View, Edit, and Delete row actions.

## Split-screen mode

Opening View or Edit for an active record keeps the user on the Records page and changes the workspace to a master-detail layout:

```text
1 part  : condensed active-record table
3 parts : selected record view or edit panel
```

The desktop layout uses:

```css
grid-template-columns: minmax(260px, 1fr) minmax(0, 3fr)
```

On narrow screens the panes stack so neither side becomes unusably narrow.

## Condensed table

In split-screen mode, the left table shows only:

- Identifier
- Year
- Age
- Sex

The condensed table intentionally hides View, Edit, Delete, PDF, AI, and row-menu actions. The entire row is the record-opening control. Click a row, or focus it and press Enter or Space, to open that record in the right panel.

The selected row is marked with row selection, a left border, bold identifier text, and visible `(selected)` text.

## Hidden page controls

While split-screen mode is active, page-level actions unrelated to the current split workflow are hidden:

- Create Record
- Deleted Records
- Export CSV
- Copy AI Prompt
- Preview AI Prompt
- Record filters

Active filters remain applied while the filter controls are hidden. Pagination remains available inside the left-side list.

## Pagination

The Records pagination footer belongs to the table container. In normal mode it spans the full table width. In split-screen mode it stays inside the left condensed-table pane and uses compact labels, such as `Rows:`, to avoid spilling under the right-side record panel.

## Record view panel

View mode reuses the existing detail behavior: record identifier, grouped dynamic fields, formatted values, PDF controls, Audit, Edit, and Delete are available from the right panel.

The View panel includes a `Back to Records` button. Back closes the selected record panel, restores the full-width table, restores the normal toolbar, and preserves table state where practical.

## Record edit panel

Edit mode reuses the dynamic record form and validation path. Save and Cancel are shown in the edit-panel header.

The View-mode Back button is hidden during editing so changes cannot be abandoned through that path.

Save validates and sends the existing update request, refreshes the selected record and list, returns to View mode, keeps the same record open, and shows `Record saved successfully.`

Cancel discards unsaved changes only after confirmation when the form is dirty. Clean Cancel returns directly to View mode.

## Dirty-edit protection

If the user edits a record and then clicks another condensed record row, the application shows:

```text
You have unsaved changes.
```

Actions:

- Keep Editing: closes the confirmation and preserves the current unsaved form values.
- Discard and Open: discards unsaved values, sends no update request, opens the selected record in View mode, and moves the selected-row highlight.

The app also registers a browser `beforeunload` guard while the split edit form is dirty.

## Routing strategy

The primary workflow uses local Records-page state so metadata filters, pagination, and scroll position are preserved when opening, editing, switching, and closing records.

Legacy URLs remain compatible:

- `/records/:id`
- `/records/:id/edit`

Both render through the Records workspace rather than a separate full-screen record page.

## Component reuse

The split panel uses `RecordWorkspacePanel` with the existing metadata queries, PDF controls, delete confirmation dialog, dynamic field display, and `DynamicRecordForm`.

`DynamicRecordForm` supports external Save/Cancel controls through a form id and reports dirty state to the workspace.

## Tests

Frontend tests cover:

- Full-table mode and toolbar visibility
- Split-screen mode
- Condensed clickable-row columns with no row actions
- Selected-row state
- Hidden filters with preserved filter state
- Left-pane compact pagination
- Back behavior and toolbar restoration
- Edit-in-panel behavior
- Save returning to View mode
- Dirty Cancel confirmation
- Dirty record-switch confirmation
- Panel delete confirmation and split-workspace close
