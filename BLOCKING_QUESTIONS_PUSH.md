# Questions for you

**No questions are open.**

## 1. Which solver should the published page use? (decided)

**Decided on 2026-12-23: option A, the page stays with the built-in solver.**
Nothing had to change: it is already the default. The question as it was asked
is kept below for the record.

The task allows python-sat, and its WebAssembly wheel works in Pyodide. But
every python-sat wheel has the Lingeling solver compiled in, and Lingeling's
licence (`web/licences/python-sat.txt`) reads: "use this software for
evaluation and research purposes. This license does not allow this software to
be used in a commercial context ... All other usage is reserved." That is not
an open-source licence, and a public website is not clearly covered. It cannot
be cut out of the built wheel.

| option | licence | speed | what it takes |
|---|---|---|---|
| **A. built-in solver (current default)** | clean | answers up to 18x18 in seconds; a 10x10 with no answer can take over a minute | nothing |
| B. python-sat wheel as it is | Lingeling's terms apply | that 10x10 took 1.4 s in the browser; large boards were not timed | `--engine python-sat`; your judgement on the licence |
| C. build python-sat for Pyodide without Lingeling | clean | as B | the Emscripten toolchain, a new build dependency |

The recommendation was C. Choosing A means no new build dependency; the page's
difficulty scores stay a little different from the command line's with
python-sat.

The same licence matters wherever python-sat is bundled and shipped. Using it
on your own machine to generate level packs is a different act from shipping
it; whether your use counts as "commercial" is a question for you, not one I
can settle.
