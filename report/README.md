# Report, papers, slides and demo preparation

Copies of the project's written deliverables, kept here so they are versioned
with the code. Every number in them comes from `data/` (see `docs/experiments.md`).

| Folder | What is in it |
|---|---|
| `report/` | Final project report, 107 pages (`Project_Report.docx` / `.pdf`), front pages per the department template, figures redrawn for black-and-white printing |
| `report/build/` | How the report is built: `restructure.py` turns `MP_Report_Warehouse_RL.docx` into the final layout, `pdf.ps1` exports the PDF with Word, `figures_bw/` redraws the charts in black and white |
| `paper/` | IJARCCE paper draft and the IEEE-format drafts |
| `presentation/` | Exam slides (`Final_Exam_Presentation`) and the earlier demo decks |
| `demo-prep/` | Final demo checklist for the team and one preparation sheet per member (`build_demo_prep.py` rebuilds them) |
| `diary/` | VTU project diaries for each member |

The build scripts use absolute paths under `L:\Major_Project\Project_Report\`,
the working folder where the report was made; edit there and copy the results
here. Backups (`_before_*`) and the signed IJARCCE copyright form are not
committed.
