# Demo video script (3 to 4 minutes)

Record in a terminal plus a browser tab on GitHub. Before recording: `python rag_pipeline.py ingest`, and have a
demo branch ready (step 3). Use a large terminal font.

## 0. Intro (15 s)
"This is a RAG system over 35 company documents in 5 departments. Search is hybrid, every answer is cited,
permissions are enforced inside retrieval, and an eval suite runs in CI."

## 1. Same question, intern vs finance manager (45 s)
```bash
python qa_engine.py ask "What was Q3 revenue?" --role intern
python qa_engine.py ask "What was Q3 revenue?" --role finance_manager
```
Say: "The intern gets the standard refusal, the same text you get for a question nobody can answer, so it doesn't
reveal that a finance document exists. The finance manager gets $48.2M with a citation to the exact chunk."
Optional: `python qa_engine.py ask "What was Q3 revenue?" --role intern --show-trace` and point at
`vector_where: {"role_intern": true}` and the retrieved chunks: none of them are financial results.

## 2. A cited answer and its trace (60 s)
```bash
python qa_engine.py ask "What is the daily meal limit when travelling?" --role employee
python qa_engine.py trace <trace_id from the output>
```
Walk through the trace top to bottom: access filters, the five retrieved chunks with semantic and BM25 scores and
ranks, the evidence-gate decision, the exact prompt, the answer and citations, latency per stage.

## 3. A change that breaks quality, caught by CI (60 s)
Prepare beforehand (CI takes about 2 minutes):
```bash
git checkout -b demo/break-quality
bash scripts/demo_break.sh gate        # or: leak
git commit -am "Loosen evidence gate" && git push -u origin demo/break-quality
```
Open the pull request. Show the red check, open the log and scroll to:
```
FAILED THRESHOLDS:
  answer_correctness=0.792 < min 0.85
  citation_accuracy=0.792 < min 0.85
  refusal_accuracy=0.444 < min 0.95
```
(With `leak`: `555 permission leak(s) detected`.) Say: "A loosened gate makes the system answer questions it
should refuse; CI blocks the merge." Then show a green run on `main` for contrast.

## 4. Metrics table (30 s)
Open `METRICS.md` (or the job summary of the green run). Mention: 0 leaks in 33,252 checks; held-out set reported
separately and honestly (9 / 11 answerable); latency per stage.

## 5. Close (10 s)
"The notebook compares chunking strategies and search modes and documents a failure I found with a held-out
set and how I fixed it."
