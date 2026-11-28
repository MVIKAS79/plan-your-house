# Floor plan → walkable 3D house: every prompt

From guipaulino.app/tour (by @guipaulinooo). Paste into Claude Code, in the folder with the plan. Swap everything in [brackets].

## The main prompt

In this folder there's a home builder's floor plan ([plan.png]) and a few photos of homes they've built. Turn the plan into a 3D house a buyer can walk through on their phone.

1. Trace the plan to scale. Read every wall, door and window from the drawing and write them to plan.json in metres: walls as centre lines with a thickness, openings with their width and height, rooms with their names. Use the dimensions printed on the sheet for the scale. Then draw your trace in orange over the drawing and check that it lines up. Fix anything that doesn't.

2. Build it in Blender with Python. Blender is here: [/Applications/Blender.app/Contents/MacOS/Blender]. Walls with real openings, floors, ceilings, roof, windows and doors. Furnish the [kitchen, living room and patio] and match the finishes, colours and mood of the photos. Real sunlight through the windows at golden hour, rendered in Cycles.

3. Render a 7-second fly-in that starts on the flat plan, lets the walls rise out of it and glides in through the back doors, plus a still of each furnished room. Vertical, 1080×1920.

4. Make the walkthrough: bake the light into the textures, export a compressed .glb and build a one-page three.js viewer for phones. A joystick to walk, drag to look around, walls you can't walk through, a small map of the plan with a dot showing where you are, and "[BUILDER NAME] · [PLAN NAME]" on screen.

Work one step at a time. After each step, render a small test, look at it, tell me what's wrong and fix it before moving on. Do the full-quality renders last. Keep everything in this folder, and when you're done tell me how to open the viewer.

## Stop 1. Trace it to scale

Show me your orange trace over the plan. If any wall is off, measure it again against the dimensions printed on the sheet and fix plan.json. Then tell me the total floor area and check it against the area on the plan.

## Stop 2. Raise the walls

Build only the shell first: walls with their door and window openings, floors and the roof. Render a quick top-down view and a 3/4 view at low quality so I can check the layout before you furnish anything.

## Stop 3. Furnish it, then turn on the sun

Furnish the [kitchen, living room and patio]. Use the photos for the floors, the cabinets and the colours. Put the sun low, golden hour, coming in through the [back doors]. Show me a still of each room.

## Stop 4. The fly-in

Render the fly-in: start straight above the flat plan, let the floors and walls rise out of it, tilt to a 3/4 view, drop the roof on, then glide in through the back doors at eye level. 7 seconds, 30 fps, 1080×1920. Test 5 frames small first.

## Stop 5. Make it walkable

Make the phone viewer feel like a game: a counter that fills up as you explore the rooms, a "You are in the kitchen" pop-up when you walk into a room, and a button that swaps the floor finish.

## Stop 6. Put it in one link

Put the viewer online so I get one link I can send. Use Vercel, walk me through the free account, and call the page "[BUILDER NAME] · [PLAN NAME]".

## The email

Write a short, friendly email to [NAME] at [BUILDER]. I turned their [PLAN NAME] plan into a 3D house buyers can walk through on their phone, here's the link: [LINK]. Attach the fly-in video. Ask if they'd like the rest of their plans done the same way. 5 sentences, no hype, no jargon.
