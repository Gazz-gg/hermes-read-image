# read-image for Hermes Agent

One tool, `read_image`: open a local image file and put it in the running model's own vision, the way a file is read. Every other agent harness has one (Claude Code's Read, Codex, Pi). Hermes only has `vision_analyze`, which often hands the image to a second "describer" model instead.

## What it does

The tool reads the file, resizes it with Pillow only when it is too big (over 3.5 MB or 2048 px on its long edge), and returns it in Hermes's own multimodal tool-result envelope. Hermes then decides with the model that is really running, fallback included:

- **a model that can see** gets the pixels and looks at them itself, with no second model and no description;
- **a text-only model** gets a plain message: no image reached it, so it should not guess or look for the content elsewhere, and it should call `vision_analyze` for a description or say it cannot see.

The plugin contains no routing logic and uses no Hermes internals, only the public plugin API (`ctx.register_tool`). A Hermes update does not erase it.

## Proven on Hermes v1.0.5 (2026-12-17)

- Nemotron 3.5 Super VL on Kilo Code: `read_image` ran in 0.00 s, and the model described the screenshot from its own vision. The provider billed one image, and no auxiliary vision call was made.
- Solar Mini 4.5 on Nous (text-only): the model said that read_image could not show it the image, then called `vision_analyze` and answered from that description. It did not invent anything.

## Install

Copy or link this folder to `<HERMES_HOME>/plugins/read-image` (`%LOCALAPPDATA%/hermes/plugins/` on Windows, `~/.hermes/plugins/` elsewhere, or `profiles/<name>/plugins/` for a profile), then:

```
hermes plugins enable read-image          # add -p <profile> for another profile
```

The tool shows up in the next session.

## Files

- `__init__.py`: the tool and its registration.
- `plugin.yaml`: the manifest.
