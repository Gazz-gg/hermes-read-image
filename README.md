# read-image for Hermes Agent

One image tool. The plugin replaces Hermes's built-in `vision_analyze`, with the same name and the same arguments, so that **a model that can see looks at the image with its own eyes**, and **a text-only model gets a written description**. There is one tool, and the model has no choice to get wrong.

## Why

Every other agent harness reads an image directly (Claude Code's Read, Codex, Pi). In Hermes, `vision_analyze` depends on configuration:

- with an `auxiliary.vision` backend set, every image is described by that second model, even for a model that can see;
- with `agent.image_input_mode: native`, a text-only model gets "Answer using built-in vision" and no image, which pushes it to guess.

A second tool next to `vision_analyze` does not solve this: both promise "you will see the image", and models pick the built-in one.

## What it does

For a local image file, the tool:

1. reads the file, resizing it with Pillow only when it is over 3.5 MB or 2048 px on its long edge;
2. asks the built-in describer (your `auxiliary.vision` model) for a description;
3. returns both in Hermes's own multimodal tool-result envelope: the image as content, and the description as `text_summary`.

Hermes then decides with the model that is really running, fallback included. A model that can see gets the pixels. A text-only model gets "You cannot see images, so a vision model described it for you:" followed by the description.

Remote URLs, `data:` URLs and crops (`region`) go to the built-in tool unchanged.

The cost: the description is computed on every call, even when the model can see and does not use it. That is one call to your auxiliary vision model.

## Requirements

- Hermes Agent 1.0 or later.
- `agent.image_input_mode: auto` (the default) and an `auxiliary.vision` model, used for the description half.
- The `tools.override` capability granted to this plugin, since replacing a built-in tool needs your consent. Without it, Hermes refuses the override and the built-in `vision_analyze` stays.
- Pillow is optional: without it, images over 3.5 MB are refused instead of resized.

## Install

```
hermes plugins install Gazz-gg/hermes-read-image --enable
```

Then grant `tools.override` to `read-image` when Hermes asks. If it does not ask, set `plugins.entries.read-image.allow_tool_override: true` in the profile's `config.yaml`. Check with `hermes plugins capabilities read-image`. Repeat with `-p <profile>` for each Hermes profile. The tool takes effect in the next session.

Update later with `hermes plugins update read-image`.

## License

MIT.
