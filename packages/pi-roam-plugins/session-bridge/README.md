# Session bridge

Lets the owner's local programs list Pi Roam sessions, read their latest answers, send them messages and stop them.
A Pi agent in a Rex terminal or a script can use it. It talks over the Pi's private data-directory socket and opens no
network port.

## What it adds

Four server commands on the data directory's socket (`server.sock`), the channel `pi-roam` itself uses:

| Command               | Arguments                               | Answer                                                                                               |
| --------------------- | --------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `session-bridge-list` | `{ limit?, project? }`                  | `{ sessions: [{ session, name, project, projectId, touchedAt, attention }] }`, newest activity first |
| `session-bridge-read` | `{ session, entries? }`                 | `{ state: "working" \| "idle", answers: [{ text, at, author }] }` (`SessionControl.answer`)          |
| `session-bridge-send` | `{ session, text, steer?, requestId? }` | `{ sent, session, requestId }`: the owner's message in the main conversation                         |
| `session-bridge-stop` | `{ session }`                           | `{ stopped }`                                                                                        |

`bin/pi-roam-sessions` is a dependency-free Node CLI over them (`pi-roam-sessions --help`). The dotfiles link it into
`bin/`, and the `pi-roam-sessions` skill in `skills/catalog/` teaches agents to use it.

## Trust

Only processes of the owner's OS user reach the socket. Its directory is private, and the same trust lets `pi-roam`
print an owner link. So a sent message is the owner's, by name, and the session's agent treats it as the owner's
instruction. Listing reads no worker. Reading, sending and stopping start a session's worker when it is down.
Archived sessions are refused.

## Install

```sh
npm install --ignore-scripts && npm run check
```

Then install this folder as a plugin source (Plugins page → Add plugin, or `pi-roam plugin install <folder>`) and
apply after edits.
