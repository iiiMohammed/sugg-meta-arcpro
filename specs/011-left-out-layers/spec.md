# 011 · Name the layers that are left out, and number the versions

Status: Approved, 2026-12-26

The tool describes only feature layers and tables. It used to ignore imagery and other layers without a word, so an author could believe that the whole map was described.

## Requirements

- FR1. When the map holds imagery or other layers that the tool cannot describe, show a warning on the **Map** entry of the form and again in the messages of the run. Imagery and other layers are listed apart.
- FR2. Name up to five layers of each kind and count the rest. Only count a name that looks private, holds a path or an address, or cannot be read.
- FR3. Leave out basemaps and group layers. Name a layer once, without its parts. Do not name a layer that holds feature layers, because those are described.
- FR4. When the map has no feature layer or table at all, say so. The run still completes, because the author may want only the answers on the map.
- FR5. A failure while the names are read never stops the run.
- FR5a. Keep the error and the warning of the form outside the tool object, because ArcGIS can use a new object for every call of the form.
- FR6. Use public version numbers from 0.1.0. Version 1.0.0 is kept for when the tool works well on most data. The number replaces the internal counter, which ended at 014, in the `tool` property of the profile. Its type stays text, and the format stays 1.

## Compatibility

Consumers of format 1 do not need `tool`. Numbers from 003 to 014 in older profiles mean versions before 0.1.0.

## Checklist

- [x] Test the warning offline: imagery, other layers, groups, basemaps, private names and a failure.
- [x] Add imagery to the ArcGIS Pro smoke test.
- [ ] See the warning on the form in ArcGIS Pro.
- [ ] Pass an independent review of the last commit.
- [ ] Pass the smoke test in a licensed ArcGIS Pro session.
