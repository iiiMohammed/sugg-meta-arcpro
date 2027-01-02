# Security

Report a problem privately with *Report a vulnerability* under **Security** on the page of this repository. A case where a
value, a name of a person or a private link gets through is such a problem. Do not open a public issue or pull request for it,
and do not attach a real project, map or metadata file: a small invented one that shows the problem is enough.
Maintainers keep known gaps private until they are fixed.

## What must always be true

- **Suggest Metadata** contacts nothing: only ArcGIS Pro reads the sources already in the map, over the connections they have.
  It asks for no credentials, publishes nothing and sends nothing to a model or another service.
- **Suggest Meanings with AI** is the only part that can contact a service, and nobody has to use it. It sends only after the
  author has seen the exact text and ticked it, and the tick lapses when the text, the address or the model changes. It sends the
  name of the layer, unless the author clears that box, and the name, alias and type of fields. It never sends a value, range, count, code list,
  definition, path or answer of the form, nor a field that is flagged as personal or has a meaning written by a person.
- The token goes only to the address that the author typed, over `https` or to the same computer. Redirects are not followed.
  The tool writes it to no file and no message, and an error never repeats what the service answered.
- An answer of a model is a suggestion for a meaning and nothing else. It is checked like text that the author types, used only after a tick, and never
  opens the values of a field. The profile names it as the origin.
- Source rows are never modified.
- A field flagged as personal keeps its counts and field information, and none of its values: not in the metadata, the
  profile, the warnings or the logs. When its name is that of an identifier, the scan compares its values in memory to say
  whether each record has another one, and then drops them.
- A field shows values, a range or a median only when its codes are declared by the source, it answers yes or no, its
  name, alias and meaning hold only words of a short list of harmless ones, or the author ticked it in the form of this map.
  A word in a field name that the tool does not know passes when the alias or the meaning is clear. A short form in a text field does not count, because prov can be a province or a provider. A personal field in the layer, or a layer or joined table named for people, such as Employees, leaves only the
  coded, yes or no and ticked fields, except when its name and alias say that it holds an editor, the organization that owns the data, or
  the address or telephone of an office. A tick never opens a personal field, and it lapses
  when the type or alias changes. The form warns at the tick, and each run and the metadata name the fields that a tick shows.
- The number of a record, such as `quake_id` or `unique_id`, that looks like the number of a person shows no values, also after a tick, and closes the fields beside it as a personal field does. It counts as
  personal when the field has a label for people, when a value is an address or an account, or, except for the number of an event such as an earthquake, when
  most values look like numbers of people.
- Invalid answers, or a cancel while profiling, leave the existing files as they were.
- The profile records the SHA-256 of the exact answers file, so a consumer can refuse answers that changed afterwards or
  belong to another run. The profile itself has no digest.
- The DCAT-AP and Croissant files hold no values of a field flagged as personal and no folder of
  a chosen download file. A layer name that looks like a path is shown as it is, with a warning. The tool reads a chosen
  download file only for its size and checksum, and never opens its address.
- The list of records that break a rule holds object IDs, layer names and field names, and no value or coordinate. Personal fields are not checked. Only the search for repeated features compares them, by a hash that stays in memory until the check ends.
  An object ID that is itself the number of a person is left out.
- Only invented data in this repository, its tests and its pictures.

## Known limits

- Finding personal fields is a heuristic. Free text and unknown fields show no values, but a person's name can stay visible in
  a field that the author ticked, in a declared code, or in one named only with words of the list, such as a category or a place.
  A plain label such as type, status or height can also describe a person, for example in a survey of households. Read both
  JSON files and the project before you share them.
- A field definition from the metadata of a source is copied into the output. The tool refuses one in which it
  recognizes personal data, but it can miss some.
- The optional tool leaves out a name or alias in which it recognizes something private. It can miss some, so read the list before
  you tick it. The chosen service can keep what it receives.
- An alias in another script, such as Arabic, is copied into the description, except for a personal field. The same checks
  apply, with the same limit.
- The saved files and the project can hold confidential information even when no field is personal.
- ArcGIS Pro can keep the values typed into the form in the project's history. Never type credentials, private contacts or
  signed URLs. The one exception is the token entry of the optional tool. In a test with ArcGIS Pro 3.8 and an invented token, the
  history and the saved project held only asterisks or nothing, and the message files, the ArcGIS folders and the log of a script held no token. Memory, crash dumps
  and the forms for scheduling or exporting a run were not tested. The history does keep the address and the model.
- An interrupted run can leave the files and the project out of step, and a `.metadata_*` folder with copies beside them. Work
  on a copy, keep a backup, and look for that folder before you share.

## Changes that need extra care

What the optional tool sends and where it sends it, the rules that flag personal fields, anything that writes a value into text, how the files are replaced, and the list of
files that go into a package ([release verification](docs/release.md)).
