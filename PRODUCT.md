# Product

Suggest Metadata drafts the description of a map and a dictionary of its fields from the data that is already in an ArcGIS Pro
project. Writing this by hand is slow, so it is often left out, and the next person cannot tell what a field means.

## Who uses it

| Who | What they need |
|---|---|
| The author of a map | A good first draft that they check and correct, not an empty form |
| The reader of the published map | To know what the data is, who owns it, how it may be used and what each field means |
| Another tool that reads the two JSON files | A stable format 1 pair, with a digest that ties the profile to its answers file |

How to use it: [README](README.md) and [author guide](docs/author-guide.md).

## What it is not

- Not a publishing tool. It has no step that uploads, shares or deploys anything.
- Not an online or model-based writer. It builds text from rules and from the data, on the author's machine. A separate tool can ask
  a model that the author chose for field meanings. It is optional, and the product must be useful without it.
- Not an exporter of data. It can describe a download in DCAT-AP and Croissant, but the author makes and uploads the file.
- Not a data editor. It reads source rows and never changes them.
- Not a compliance check. It cannot say that a map holds no personal data.

## When goals pull apart

Say so when this order decided something.

1. Personal values stay hidden, before a richer dictionary.
2. The author's data and saved answers stay intact, before finishing a run.
3. An honest gap or warning, before a confident guess.
4. Files that existing consumers can still read, before a tidier format.
5. Speed on large layers, before one more statistic.
