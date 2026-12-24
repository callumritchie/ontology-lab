# Page designs

Drafts of four short pages that will replace the app's current screens. The app doesn't use them yet.

1. **Problem**: a simple question can have several right answers.
2. **Ontology**: a map of linked meanings.
3. **Payoff**: a computer can follow the links to an answer.
4. **Verdict**: whether you need one depends on your situation.

The files in `pages/` are templates for a design tool. They need its `support.js`, which isn't included, so they won't display if you open them directly.

With the app running (`python -m server`), from the repo root:

```sh
python design/failures.py   # page 3's figures, worked out by two methods
python design/build.py      # writes design/pages
node design/check.js        # figures, and any gaps in the templates
node design/measure.js      # height, words and text size at three screen sizes (needs Google Chrome on a Mac)
```
