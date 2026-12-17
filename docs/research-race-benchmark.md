# One-race Research Lab benchmark

This command reruns the simulator at the frozen qualifying forecast's original seed and simulation count. The Research Lab verifies the archive, pre-race timestamps, source and package versions, and parity before scoring. It uses the post-race packet only for scoring and does not change the live model, research registry or Discord.

From the project root, using the existing Research Lab environment:

~~~powershell
.\outputs\research_lab\.venv\Scripts\python.exe -m scripts.research_race_benchmark outputs/app_runs/20261128T210247Z_e15c3a2f outputs/app_runs/20261130T000246Z_b7857ec9 --unclassified ALO STR LIN --classification-url https://www.fia.com/system/files/decision-document/2026_qatar_grand_prix_-_final_race_classification.pdf
~~~

For another race, use a supported frozen Q forecast and its own Workbench score folder. Check the official classification. Pass all unclassified driver codes with --unclassified, or pass the flag with no codes if every driver was classified. Some feeds assign numeric positions to unclassified drivers, which are not official finishes. This command supports unclassified retirees at the end of the ordering, not missing or disqualified drivers.

By default each run goes in a new folder under outputs/research_lab/benchmarks/. Use --output to choose a new directory. benchmark.json contains scores and provenance; driver_scores.csv contains the driver comparison.

- Threshold RPS averages the win, podium and top-10 Brier scores over all starters. Lower is better. Unclassified drivers count as negatives for those three outcomes.
- Finish MAE is the mean absolute error in places, measured only for classified drivers. The grid baseline predicts everyone finishes in their frozen pre-race grid position.
- This one race checks the workflow, not general model accuracy.
