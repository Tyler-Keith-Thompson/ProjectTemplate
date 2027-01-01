# The MCP server

`Tools` is the server, a library so tests reach every tool; `ProjectNameMCP` only starts it on
`StdioTransport`. Claude Code launches the installed binary (`just install`) for each session.

- Standard output carries only MCP messages: any other byte there corrupts the stream and the
  client drops the server. Never `print`; diagnostics go to standard error, and a logger to
  `StreamLogHandler.standardError`. The SDK's own loggers write nothing unless given one.
- A tool is a `ToolHandler`: a name, a description written for the calling model, a JSON schema
  for its arguments and annotations, then work that takes a `Decodable` type and returns an
  `Encodable` one or throws an `Encodable` error. Results and errors encode as JSON objects. Add
  it to the `tools:` list in `Sources/ProjectNameMCP`, a row in the README's tool table, and tests.
- The schema and the `Decodable` type describe the same arguments; a test calls the tool with
  each argument wrong and expects `invalidArguments`.
- Annotations are promises the client acts on: `readOnlyHint` only when the tool changes
  nothing anywhere, `destructiveHint: false` only when no write can lose data, `idempotentHint`
  only when repeating a call changes nothing more, `openWorldHint` whenever the tool reaches past
  this machine. A test pins each tool's annotations.
- The calling model has other tools (a shell, the network), so a result is a channel into it.
  Text a tool didn't write itself (web pages, files, messages, other people's data) is untrusted:
  return typed values (numbers, enums, identifiers, URLs the server builds) rather than that text,
  and test that injection text in the input never reaches the output. A tool that must return
  untrusted text says so in its description. Errors name a reason, never echo the request.
- Secrets (API keys, tokens) come from the Keychain or the environment Claude Code passes
  (`claude mcp add -e`), never arguments, files in the repo or results.
- Tests run a real `Client` against the server over `InMemoryTransport.createConnectedPair()`, one
  server per test, and disconnect and stop it at the end.
- After a change to the executable or to what reaches standard output, `just install` and
  `claude mcp list` (or a new session) to see it connect.
