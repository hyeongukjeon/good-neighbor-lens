# lablab submission text (draft)

**Title:** Good Neighbor Lens: an AI agent that audits how data centers meet the street

**Short description (≤ 255 characters):**
AI is filling cities with data centers. Good Neighbor Lens turns street photos, a short walking video and open map data into an evidence-based audit of a data center's street impact, plus a design brief a planner approves.

**Track:** Specialized AI Agents
**Tags:** AI agents, computer vision, urban planning, data centers, Claude, SAM 3, OpenStreetMap, human-in-the-loop

**Long description:**

Data centers are the brains of the AI era, and they are being built at record pace, more and more of them inside cities. The next step makes this more urgent: physical AI. Data centers run the AI, the AI runs robots, and robots that can build will build more data centers. Once that loop speeds up, the rules for how a data center treats its neighbours (setbacks, screened equipment, an active frontage, room for public life) matter more than ever, and they have to be checked on the street, with evidence, not assumed.

Data centers are being built at record pace, and more and more of them sit inside cities. For the people next door they often mean a block-long blank wall, a security fence and humming cooling units. Local governments abroad are responding with design rules (Fairfax County now requires cooling and power equipment to be screened and sets setbacks from homes; Loudoun County asks for windows on principal facades and natural screening), but checking these qualities on the street, and seeing whether people still walk and linger next to the building, is done by hand, if at all.

Good Neighbor Lens is a specialized agent that does this check from evidence anyone can collect with a phone:

1. **Frontage.** Every geotagged photo, and a frame every ~5 m of a walking video, is segmented with SAM 3 text prompts (wall, window, glass, fence, gate, trees, shrubs, outdoor AC units, cooling towers, generators, benches, people). From the masks we compute the blank-wall ratio, window ratio, fence share, greenery and visible equipment.
2. **Public life.** YOLO11-pose with ByteTrack counts every unique pedestrian met while walking, sitting vs upright, per 100 m, and compares the data-center frontage with the opposite sidewalk or the neighbouring blocks.
3. **Context.** OpenStreetMap gives distances to homes, schools and transit, and the homes inside 61 m and 152 m setback rings.
4. **Agent.** Claude (tool use) reads these summaries, checks the site against a checklist distilled from Fairfax, Loudoun, ULI and the Gehl Public Life Data Protocol (international benchmarks, not Korean law), looks at up to four face-blurred evidence images to confirm what the numbers suggest, and writes a Good Neighbor brief: findings and two to four ranked, located interventions, each linked to its evidence.
5. **Human approval.** In the web app a planner approves, edits or rejects each recommendation; decisions are saved and exportable.

We ran it on 10 data centers in Seoul (1,198 street images, 4.7 km of sidewalk, 755 pedestrians). The result is a "Seoul Data Center Street Audit": a map and ranking by a transparent Good Neighbor Score, a per-site comparison of the data-center frontage with its control, an evidence viewer with toggleable masks, the checklist, and the brief. Example: at one site, walkers met 5.1 pedestrians per 100 m along the data center and 19.3 on the opposite sidewalk of the same street.

Privacy by design: faces, licence plates, logos, signs and screens are blurred on the analysis machine before anything is published; raw video never leaves it; operators are not named (sites use codes); entrance and security close-ups are excluded.

Who it is for: planning departments (permits and post-construction checks), developers and operators (community acceptance), and neighbourhood groups and journalists (evidence instead of anecdotes). The same engine works for any public space.

Built with: Claude (Anthropic API, tool use), SAM 3 (Meta), YOLO11-pose + ByteTrack, OSMnx / OpenStreetMap, Python, React + Vite + MapLibre GL.
