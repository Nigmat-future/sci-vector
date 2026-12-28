# Edit with your own model

Open your figure in [Browser Studio](https://sci-vector.pages.dev/import), select a layer and choose **AI edit**. Studio has no built-in model. Opening the panel does not send a request to a provider. Any text in the command field comes with you.

Choose **API key** to send a request directly to a model endpoint. Choose **Codex** or **Claude Code** to work in your own signed-in client. For an occasional edit, [Copy & paste](#copy-and-paste) needs no connector or API key. **Local** commands, direct edits and exports work without configuring AI.

## Review the request

**Selected** shares the instruction, drawing title and dimensions, plus the selected layer's ID, label, bounds, colour and any text or visibility information. Choose **Whole drawing** to include other layers and allow changes to them. Open **Inspect shared data** to read the text before sharing. The API option can also send a PNG preview of the **entire** visible drawing, even when you select just one layer. This is off by default.

- In Browser Studio, request a colour change or rewrite an existing label. Select a chart layer to edit its appearance. To change the values, update the source table in the inspector.
- On the vesicle example, request a tint, movement, scale change or visibility change for a layer. Use the detail view for individual strokes.
- On a PNG study, change colours or replace existing text. Try “Change 8 to 9 and make the ring teal” on the root of the binary tree. Check the label against the source before reuse.

The model proposes up to 32 layer edits. The browser validates the fields and layer IDs, then draws the proposal. **Show original** switches between views. Check the list against your instruction. **Apply changes** commits the edits together. Closing the preview discards them. Use **Undo** in Browser Studio or on the vesicle, or **Undo AI edit** immediately after applying a PNG study edit.

## Use an API key

1. Select the **API format** supported by your provider. Enter its **Base URL** and exact **Model** ID.
2. Verify the destination shown beside **Request preview**. Enter a restricted **API key** issued for that provider. A local server that accepts anonymous requests can use a blank key.
3. Optionally choose **Test connection**. It sends a fixed short request using your model and credentials. The test excludes the figure and your instruction. Your provider may charge for it.
4. Choose **Request preview**. The browser makes one direct request to the displayed URL. Check the result before applying it.

| API format | Example Base URL | Appended path |
| --- | --- | --- |
| Chat Completions | `https://api.openai.com/v1` | `/chat/completions` |
| OpenAI Responses | `https://api.openai.com/v1` | `/responses` |
| Anthropic Messages | `https://api.anthropic.com/v1` | `/messages` |

A compatible provider can use its own versioned path or the full endpoint. A bare origin defaults to `/v1`. Use HTTPS. HTTP is allowed only on `127.0.0.1` and `localhost`, for example `http://127.0.0.1:8080/v1`. URLs with embedded credentials, queries or fragments are rejected. Redirects are blocked. Choose a model that can return JSON and, if you include the preview, supports images.

**Billing and privacy.** Your API provider sets usage charges and data retention. Chat subscriptions and API billing are separate. The browser sends the key in a request header to your chosen endpoint. Sci Vector has no relay server. It keeps the key in memory and omits it from tab storage, the drawing and exported files.

Closing the AI dialog clears the key, including when you choose **Apply changes**. When you reopen the dialog, the Base URL, API format and model are still there. The key also clears when you change the address, API format or client, or when you reload or leave the page. Choose **Clear key** to remove it while the dialog stays open. Use a trusted browser and endpoint. Avoid shared computers, untrusted extensions and privileged account keys.

**If the request fails.** The provider must allow cross-origin browser requests (CORS) from `https://nigmat-future.github.io` with the required authentication headers. Some providers accept server-side calls only. Use a supported endpoint or the client route below. For a local model, allow local network access when your browser asks. Check the model ID, format and quota. Requests time out after 90 seconds. Cancelling discards any reply but the provider may already have processed the request.

## Use Codex or Claude Code

Sign in through your own local [Codex](https://developers.openai.com/codex/auth/) or [Claude Code](https://code.claude.com/docs/en/authentication) client. If your plan includes the client, select its subscription sign-in and check the active account. A client configured with API credentials may bill API usage instead. Your client controls the model, permissions, limits and billing. Never paste a login token, cookie or password into Sci Vector.

The optional [MCP connector](play/sci-vector.mjs) passes the request and reply between a local client and this browser. **You ask the client to perform each edit.** The connector cannot start a model run, read account credentials, or edit the drawing on its own.

### Set up once

Use the same computer for the browser and the local client. Install a supported [Node.js](https://nodejs.org/) version (18 or newer). In **AI edit**, choose your client and expand **Set up once**. Download [sci-vector.mjs](https://nigmat-future.github.io/sci-vector/sci-vector.mjs) into a folder you control. Keep it there. The connector has no package dependencies.

Open a terminal in that folder. Run just the command for your client. The page also has **Copy command**.

**Codex** in macOS Terminal or a Linux shell

```sh
codex mcp add sci-vector -- node "$PWD/sci-vector.mjs"
```

**Claude Code** in macOS Terminal or a Linux shell

```sh
claude mcp add --transport stdio --scope user sci-vector -- node "$PWD/sci-vector.mjs"
```

**Windows PowerShell** (choose one)

```powershell
codex mcp add sci-vector -- node "$PWD\sci-vector.mjs"
claude mcp add --transport stdio --scope user sci-vector -- node "$PWD\sci-vector.mjs"
```

Restart the client. See the official [Codex MCP](https://developers.openai.com/codex/mcp/) and [Claude Code MCP](https://code.claude.com/docs/en/mcp) guides for configuration and tool permissions.

### Link a tab and request an edit

1. In your signed-in client, ask “Use Sci Vector’s `pair_browser` tool and show me the code.” Approve the tool if prompted.
2. In **AI edit**, choose the same client, paste the single-use **Pairing code** and click **Link this tab**. Allow local network access if prompted. Pairing alone shares no drawing.
3. Write your instruction, check the scope and click **Share request**. Leave the tab open.
4. In **the same client session**, say “Read my Sci Vector request with `read_figure` and return your changes with `propose_edit`.” These are the only tools needed for the edit.
5. Review the proposal in the browser. Use **Disconnect** when finished.

The connector listens on a random port on `127.0.0.1` when you request a code. It accepts the published site origin only. A pairing code expires in **3 minutes**, a link in **30 minutes**, and a pending request in **5 minutes**. A new pairing code replaces the previous link. The connector keeps one shared request in memory. Your client may retain its conversation and send it to its model provider. Cancelling cannot retract text a client has already read.

If the client is remote, runs in a separate network environment or cannot use local MCP tools, use the manual option below. To remove the connector, run `codex mcp remove sci-vector` or `claude mcp remove sci-vector --scope user`, restart your client and remove the downloaded script.

## Copy and paste

Choose **Copy & paste** directly, or open **Codex** or **Claude Code** and choose **Connection → Copy & paste**. Enter an instruction and select **Copy request**. Paste it into your signed-in chat. Copy the JSON answer back into **Reply** and choose **Preview reply**. The same validation and review apply. If clipboard access is blocked, select the text in **Inspect shared data** manually.

The regular **Preview** command on the vesicle and all manual edits and exports run in the browser without a model. For your own files, see [Studio](studio.md).
