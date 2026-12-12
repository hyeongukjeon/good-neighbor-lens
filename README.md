# Good Neighbor Lens

**An AI agent that audits how data centers meet the street.**

AI is filling cities with data centers. For the people who live next to them, a data center often means a long blank wall, a security fence and humming cooling units. Local governments abroad have started to write design rules (screened equipment, windows on principal facades, setbacks from homes), but checking what actually happens on the sidewalk, and whether people still walk and linger there, is still done by hand, if at all.

Good Neighbor Lens turns **street photos, short walking videos and open map data** into an evidence-based audit of a data center's street-level impact, and a **design brief** that a planner reviews, edits and approves. The agent gives evidence; a person decides.

Built for **Agent Stack 48** (lablab.ai), track *Specialized AI Agents*.

- Live demo: https://good-neighbor-lens.vercel.app
- Demo video: _(YouTube link added at submission)_ · 2:52, built from the same data with Blender + HyperFrames (`tools/film`)

![Good Neighbor Lens: evidence viewer with SAM 3 masks next to the walk on the map](web/public/shots/evidence.png)

![architecture](docs/architecture.svg)

## What it does

For 10 data centers in Seoul (site codes only, operators are not named):

1. **Physical frontage (SAM 3).** Every geotagged photo and a video frame every ~5 m of walking is segmented with SAM 3 text prompts: building, wall, window, glass curtain wall, fence, security gate, shrub, street tree, bench, outdoor AC unit, cooling tower, generator, person, sidewalk. From the masks: blank-wall ratio, window ratio, fence share of the street edge, greenery, visible equipment.
2. **Public life (walking video).** The videos are walks along the sidewalk, not fixed cameras. YOLO11-pose + ByteTrack count every unique person met, with sitting vs upright from body keypoints, giving pedestrians per 100 m walked. The data-center frontage is compared with a control: the opposite sidewalk or the neighbouring blocks of the same walk.
3. **Context (OpenStreetMap).** Distance to homes, schools, subway, parks; residential buildings inside the 200 ft / 500 ft setback rings; land use within 300 m.
4. **Agent (Claude, tool use).** Claude calls `get_site_summary`, `check_guidelines`, `compare_sides`, `rank_sites`, `list_evidence`, `view_image` (it looks at up to 4 face-blurred overlays to confirm what the numbers suggest), then `propose_intervention` (2 to 4, ranked, located, each linked to evidence) and `write_brief`.
5. **Human approval.** In the web app every recommendation can be approved, edited or rejected; decisions are saved and exportable as JSON.
6. **Web app.** Map of the 10 sites with a Good Neighbor Score, per-site panel with frontage-vs-control comparison, evidence viewer with toggleable SAM 3 masks, checklist and brief.

## Guideline checklist (international good-practice benchmarks, not Korean law)

| Item | Source | Evidence |
|---|---|---|
| Cooling / power equipment enclosed or screened | Fairfax County ZOA 2024; ULI 2024 | SAM 3 AC unit / cooling tower / generator visible from the sidewalk |
| Setback from residential (200 ft / 61 m; best practice 500 ft / 152 m) | Fairfax County; Loudoun County 15 Best Practices | OSM distance to residential |
| Windows / active uses on principal facades | Loudoun County; ULI 2024 | Blank-wall and window ratio |
| Natural screening (trees, hedges, buffer) | Loudoun County; Fairfax County | Greenery share |
| Avoid long fenced / walled edges | ULI 2024 | Fence + gate share of street edge |
| People still walk and linger along the frontage | Gehl Institute Public Life Data Protocol (method) | Pedestrians / 100 m, sitting, frontage vs control |
| Transit proximity (reported for context) | Fairfax County | OSM distance to subway |

Sources: [Fairfax County data center zoning amendment (2024)](https://www.fairfaxcounty.gov/news/board-supervisors-approve-new-data-center-zoning-ordinance-amendment) · [Loudoun County, 15 Best Practices for Communities Considering Data Centers](https://www.loudoun.gov/DocumentCenter/View/217610/15-Best-Practices-for-Communities-Considering-Data-Centers) · [ULI, Local Guidelines for Data Center Development (2024)](https://knowledge.uli.org/-/media/files/research-reports/2024/uli-data-center-whitepaper_hm_2024-11-12_final-final-round.pdf) · [Frankfurt, Steuerung von Rechenzentren](https://www.stadtplanungsamt-frankfurt.de/steuerung_von_rechenzentren_22137.html) · [Gehl Institute, Public Life Data Protocol](https://github.com/gehl-institute/pldp)

## Good Neighbor Score (transparent heuristic)

0 to 100, computed on the data-center frontage: active facade (1 − blank-wall ratio) 30, greenery (capped at 30 % of view) 20, no exposed equipment 15, open edge (no fences) 15, street life (pedestrians / 100 m, capped at 15) 20. It is a conversation starter for ranking, not a standard.

## Privacy by design

- Faces are blurred (pose-model head blur plus the top of every SAM 3 person mask) and license plates are blurred (SAM 3 prompt) **before** any image leaves the analysis machine.
- Raw video and full-resolution photos are never published; the public app gets aggregated metrics and a face-blurred sample of about 45 images per site.
- Data center operators are not named; sites use codes (L19, E25, …). Close-ups dominated by security gates are excluded from the public sample.

## Repository layout

```
pipeline/   ingest.py (photos, EXIF, logs, 5 m frame sampling) · frontage.py (SAM 3) · people.py (YOLO11-pose + ByteTrack, face blur)
            context.py (OSMnx) · summarise.py · export.py (blurred sample) · run_gpu.py
agent/      agent.py (Claude tool-use loop, briefs) · guidelines.py (checklist)
            snap.py (walk points onto the sidewalk)
web/        Vite + React + MapLibre GL app; web/public/data = published, aggregated outputs
tools/film/ 3D explainer film: OSM clay model in Blender (EEVEE), glass data panels in HyperFrames
```

## The film

`tools/film` turns the same published data into a 2-minute explainer: a white clay model of each site built from OpenStreetMap
(buildings, roads, sidewalks, trees), the data center and the walk in neon orange, people walking at the counted density, setback rings,
and HyperFrames glass panels pinned to the model through per-frame screen anchors exported from Blender.

```bash
python tools/film/scene_data.py L19 L05 seoul          # OSM + published data -> local-metre scene JSON
python tools/film/tts.py tools/film/narration.json outputs/film/audio
python tools/film/shots.py && tools/film/render_all.sh  # Blender 5.x, EEVEE, ~0.5 s/frame on an RTX 4070
python tools/film/build_hf.py && cd outputs/film/hf && npx hyperframes render   # Node >= 22.19
```

## Run it

```bash
# Python 3.12, CUDA GPU (8 GB is enough when steps run one at a time)
uv venv .venv && uv pip install --python .venv torch torchvision --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv "transformers>=5.17" accelerate opencv-python pillow pandas anthropic python-dotenv osmnx geopandas ultralytics
cp .env.example .env            # ANTHROPIC_API_KEY, data paths

python -m pipeline.ingest all   # photos + frames
python -m pipeline.run_gpu      # SAM 3 frontage, then pedestrians
python -m pipeline.context L19 L06 ...
python -m pipeline.summarise && python -m pipeline.export
python -m pipeline.snap         # put walk frames and photos back on the sidewalk they were shot from
python -m agent.agent all && python -m agent.agent audit

cd web && npm install && npm run dev
```

**SAM 3 weights are gated.** Request access to [`facebook/sam3`](https://huggingface.co/facebook/sam3) on Hugging Face and log in with `huggingface-cli login`. The weights are not redistributed here.

## Limits

One walk on one day per site; GPS on walking videos is interpolated between the start point and the next geotagged photo, then snapped to the sidewalk (the logged side where the field log records it, otherwise the side the GPS track keeps along the walk); segmentation is automatic and can confuse boundary walls with facades. The agent is told to say so and to prefer comparisons (frontage vs control, site vs 10-site median) over absolute claims.

## Credits and licences

Street imagery: the author's own photos and videos. Map data © OpenStreetMap contributors, ODbL. Basemap: OpenFreeMap / OpenMapTiles. SAM 3 by Meta (SAM licence). YOLO11 by Ultralytics (AGPL-3.0). Agent: Claude by Anthropic.
