# Page designs

The designs for the app's four main pages. `build.py` writes the designs and the app's copy of their words and figures (`ui/src/story.json`) together, so the two can't drift apart.

1. **Problem**: a simple question can have several right answers.
2. **Ontology**: a map of linked meanings.
3. **Payoff**: a computer can follow the links to an answer.
4. **Verdict**: whether you need one depends on your situation.

The files in `pages/` are templates for a design tool. They need its `support.js`, which isn't included, so they won't display if you open them directly.

With the app running (`python -m server`), from the repo root:

```sh
python design/failures.py   # page 3's figures, worked out by two methods
python design/build.py      # writes design/pages and ui/src/story.json
node design/check.js        # figures, and any gaps in the templates
node design/measure.js      # height, words and text size at three screen sizes (needs Google Chrome on a Mac)
(cd ui && npm run build)
node design/compare.js      # compares every page and option in the app with its design (also needs Chrome)
```
