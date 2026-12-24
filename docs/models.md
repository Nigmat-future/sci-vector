# Let a model read, let the engines draw

Every command works without a model. A model can add one thing the local rules lack: it reads the picture or the paper and says what is there. It returns names, rough outlines, quotes or steps in a fixed format. The local engine checks that record and does the drawing. A model never writes a path, a coordinate of a finished curve or a file.

| Command | The model reads | It returns | The engine then |
| --- | --- | --- | --- |
| `reconstruct` | The page and enlarged tiles, recognized text | Names with rough outlines | Collects whole objects from the real shapes |
| `narratives --paper` | The parts of the paper that matter | Subjects, relations and the sentence behind each | Rejects a relation whose quote is not in the paper |
| `studio edit` | Object names, kinds and boxes | Targets and operations | Previews the same steps a typed command would make |
| `animate` | Object names, kinds and boxes | An ordered list of actions | Compiles a timeline |

## Three ways to connect

**Your coding agent, through a folder.** Best with Codex or Claude Code, because the agent can look at the pictures again. Nothing leaves your computer except through that agent.

```bash
python sci-vector/scripts/sci_vector.py reconstruct figure.png -o out/figure --ask out/question
# Ask your agent: "Read out/question/task.json and its pictures. Write reply.json beside it."
python sci-vector/scripts/sci_vector.py reconstruct figure.png -o out/figure --reply out/question
```

A reply only fits the exact input and version it was asked for. If either changed, export the question again.

**A signed-in client, in one step.** `--model claude` or `--model codex` starts your installed client in a temporary folder. Claude Code runs with tools disabled. Codex runs in read-only mode with a prompt to use no tools. The client handles its own sign-in. Set `SCI_VECTOR_CLAUDE` or `SCI_VECTOR_CODEX` to the full path if the client is not on your `PATH`.

```bash
python sci-vector/scripts/sci_vector.py reconstruct figure.png -o out/figure --model claude
```

**An API or a local server.** `--model api` uses any endpoint that speaks Chat Completions, OpenAI Responses or Anthropic Messages. `--model local` uses the loopback server from the [local model guide](local-model.md).

| Variable | Meaning |
| --- | --- |
| `SCI_VECTOR_API_URL` | Base URL, for example `https://api.openai.com/v1`. HTTPS, or HTTP on this computer |
| `SCI_VECTOR_API_FORMAT` | `chat` (default), `responses` or `messages` |
| `SCI_VECTOR_API_MODEL` | Model ID from your provider. Reading a figure needs one that accepts pictures |
| `SCI_VECTOR_API_KEY` | Read from the environment for this one request and never stored |

## What is sent

Only the question in `task.json`: the rules, the data in the table above, the pictures and the reply format. Run `--ask` first to read it in full. File names, folder paths and other figures are not included. An unpublished figure or manuscript is still confidential, so check your provider's terms before you send one.

Sci Vector makes one request or client invocation per command. The HTTP client refuses redirects and does not retry or switch providers. A signed-in client controls its own network behaviour. The timeout is ten minutes.

For image reconstruction, inspect `reading.applied` and `reading.skipped` in the output. Valid objects can be kept when individual suggestions fail. A skipped item includes a reason. Read the warnings and review any estimated paint under label lines. Model-assisted edits in Studio return a preview.

A model can still misread a figure. Compare names and outlines with the original, and read the quote behind every arrow.
