# Example scripts

Each of these did a real job on one project and was copied here with the
project-specific parts taken out. Read them as worked examples: expect to change
constants, bone numbers and paths for your own material. Usage is at the top of
each file.

| Folder | What | Needs | Most likely to need adapting |
|---|---|---|---|
| `motion-capture/` | video of a person to a cleaned-up BVH, plus preview and retarget | Blender 5, ComfyUI with SAM 3D Body; MPFB2 for `retarget.py` and `sidebyside.py` | bone numbers are for the 127-bone MHR body; thresholds were set on one 16 s clip |
| `character-study/` | render rounds of character looks and a page to choose from | ComfyUI | the server address and the model graphs |
| `blockout/collide.py` | find solid things passing through each other | numpy | tolerances; how your scene names its parts |
| `blockout/gait.py` | a quadruped walk driven by distance covered, feet that do not slide | nothing | every constant is a house cat; you supply the rig |
| `keyframes/paste_region.py` | keep only the edited part of an edited still | Pillow | the box |
| `picture-book/build.py` | a readable book page from a project's stills and captions | nothing | model names, the page styling |
| `outline/outline.py` | a draft story outline and who's-who from a text, with checks, for the render page | an OpenAI-compatible model server | the prompts |
| `outline/overview.py` | top-level overview of a long book: draft, check against the text, correct (headless Claude Code) | the `claude` CLI | the model, the prompts |
