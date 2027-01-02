# 020 · Optional AI suggestions for field meanings

Status: Approved by the owner on 2027-01-01.

Rules explain about three of four fields on maps that they have not seen. Two tests on different public layers gave nearly the same figures (about 7% of the meanings shown wrong, 20% of the fields without one), although many wrong meanings were corrected in between. Most errors are Arabic words with two readings, where the other fields of the table show which one is meant. A language model can use them. This feature is optional and off by default. Whoever does not open it has a toolbox that contacts nothing, as before.

## What the author does

1. Opens a second tool, **Suggest Meanings with AI**, and chooses the map and the folder.
2. Enters the address of a service that speaks the OpenAI protocol, the name of a model and, when the service needs one, a token.
3. Runs it. This first run sends nothing. It shows the exact list that would be sent.
4. Ticks **Send this list** and runs again. The suggestions are saved beside the other files of the map.
5. Opens **Suggest Metadata**. Each suggestion stands under **Fields** beside the field, and the author ticks the ones to use, or types another meaning.

## Requirements

### What leaves the computer

- FR1. The request holds the name of the layer or table and, for each field, the name, the alias and the type, with fixed instructions. It holds no value, range, count, code list, definition, path, database or server name, and no answer of the form.
- FR2. Fields flagged as personal, and fields with a meaning written by the author, and fields whose meaning **Suggest Metadata** takes from the shared defaults or from the answers for another map, are not in the request. A field that the last run flagged from its values counts as personal. When two other maps disagree on a meaning, neither is taken and the field is sent.
- FR3. The author can leave out the names of the layers. They are then numbered.
- FR4. Nothing is sent before the author has seen the list. The tick counts only for the same list, address and model, and for the person and computer that the list was shown to. After a change the tool shows the new list and sends nothing.
- FR5. A name or alias that holds a private value, by the checks of the existing tool, is left out with its field.

### Connection and token

- FR6. Only `https`. Plain `http` is accepted only for this computer. An address with a login or a query is refused. Redirects are not followed.
- FR7. The token is typed for each run. It is not in the project, the saved files, the messages, an error or a log of this tool.
- FR8. The tool uses the standard library of Python. It sends one table at a time, stops when the author cancels, and has a time limit.
- FR9. A failure changes no file and says what to check, without the answer of the service.

### What comes back

- FR10. The answer is accepted only as one short line of English for a field that was sent, or as empty. Everything else is dropped: other fields, long text, markup, web addresses and private values.
- FR11. The model decides nothing else. What is personal, which values are shown, units, keys and links stay with the rules and the author.
- FR12. A suggestion is used only after the author ticks it. It never replaces a meaning by the author. A suggestion lapses when the alias or type of its field changes.
- FR13. The saved profile says that the meaning came from a model and was accepted by the author. The answers record the accepted text under `ai_meanings`, so that the origin does not depend on another file. A text that the author rewrites is the author's own. The exact words of a saved suggestion count as accepted, unless the form shows the suggestion without a tick or the saved answers already hold the words as the author's own. An accepted text counts for one map and is not taken into another.

### Wording

- FR14. The constitution, `SECURITY.md` and the README say that the toolbox contacts nothing unless the author opens this tool and ticks the list.

## Acceptance

- Tests with an invented service on this computer cover each requirement, among them a service that redirects, hangs, fails, answers with other fields, or repeats the token.
- No invented personal value, and not the token, is in the request, the files or the messages.
- A run by hand in ArcGIS Pro: list, tick, send, accept one suggestion, correct one, save, open again.
- A search after that run finds the token neither in the project nor in the history or logs of ArcGIS Pro.
- A blind test on at least 20 new public layers, half of the fields with a Latin name and an Arabic alias, with coded domains: rules alone against rules with a model. Limits: at most 2% wrong, at least 85% right, at most 15% empty. When they are missed, the tool is called experimental and the figures are stated.

## Not included

Meanings of codes, descriptions, keys, units, saved tokens, several services at once, a model inside the toolbox, and sending without the list.
