# Tutorial: build the water cleaner

- **Part A** gives you the finished 3D model.
- **Part B** teaches you to model it yourself in Blender.
- **Part C** trains the vision model on pictures from Blender and runs it in C.
- **Part D** starts the server, shows a whole fleet of simulated devices and moves one.

## Before you start

- Get Blender from https://www.blender.org/download/. The scripts were tested with version 5.3.1.
- Free some disk space first; keep at least 5 GB available.
- 1 Blender unit = 10 cm. The water surface is at height 0.

## Part A: get the finished model

1. Open Blender and choose **General**.
2. Open the **Scripting** tab at the top.
3. Click **Open** and choose `model/build_cleaner.py`.
4. Click **Run Script** (the play button). It clears the current scene, so use a new file.
5. Go back to the **Layout** tab. Press **Numpad 0** for the camera view.
6. Hold **Z** and choose **Rendered**.

To see another version, change `MODE` near the top to `"cutaway"`, `"exploded"` or `"animation"` and run it again.

The model with screw holes, seals and wall thicknesses is a different one. [cad/README.md](cad/README.md) shows how to open and change it.

The [3D page](https://chihebbencheikh1.github.io/skimmer-fleet/) shows the same model. After a change, run `blender -b -P model/export_web.py` to make its files again.
If a part moved, also change the place of its dot in `docs/index.html`, and take new pictures of the page for `poster.webp` and `share.jpg`.

**Exercise:** make the solar panels smaller: set `PANEL_WIDTH` to `2.0` and save. Then run `python3 design/budget.py`.
It now says `FAIL solar covers a day`: the design no longer has enough power. Put it back to `3.4`.

## Part B: model it yourself

### Keys you need

| Key | Action |
|---|---|
| Middle mouse / Shift + middle mouse | Turn / move the view |
| Shift + A | Add an object |
| G, S, R | Move, scale, rotate. Add X, Y or Z to lock a direction |
| Tab | Switch between Object and Edit mode |
| 1, 2, 3 (Edit mode) | Select points, edges, faces |
| E, I | Extrude, inset |
| Ctrl + B | Round an edge |
| Ctrl + A | Apply scale. Do this before adding modifiers |
| Ctrl + Z | Undo |

### 1. Bin
1. Shift + A > Mesh > **Cylinder**. In the small panel at bottom left, set Vertices 96, Radius 1.7, Depth 3.7.
2. G, Z, `-3.35`, Enter.
3. Tab, press 3, select the top face, press X > **Faces**. The bin is now open.
4. Tab. Add a **Solidify** modifier, Thickness 0.1.
5. Right-click > **Shade Auto Smooth**.

### 2. Floating rim
A thin ring slides inside the bin. It hangs from three small floats, so its edge stays 10 mm under the water.
1. Ring: add a **Cylinder**, Vertices 96, Radius 1.57, Depth 2.5, Cap Fill Type **Nothing**. Move it to Z `-1.35`. Add **Solidify**, Thickness 0.03.
2. Float: press Shift + C, then add a **Plane** of Size 1. Press Tab, then R X `90` Enter, S X `0.46` Enter, S Z `0.35` Enter, G X `1.77` Enter and G Z `0.125` Enter. Press Tab again.
3. Add a **Screw** modifier: Angle 60°, Steps 24 for both Viewport and Render. The plane becomes a curved float.
4. Press R Z `60` Enter. Then press Shift + D, Enter, R Z `120` Enter, and repeat that once for the third float.

### 3. Bag
1. Add a **Cylinder**: Vertices 40, Radius 1.35, Depth 2. Move it to Z `-2`. Delete its top face.
2. In Edit mode, press Ctrl + R over the side, scroll to 6 loops, click, then right-click.
3. Select the bottom face and press S `0.7` Enter.
4. Tab. Add a **Wireframe** modifier, Thickness 0.035.

### 4. Pump
1. Add a **Cylinder**: Radius 0.75, Depth 0.7, at Z `-4.75`.
2. In Edit mode, select the top edge ring and press Ctrl + B to round it.
3. Add the outlet pipe: a cylinder with Radius 0.2 and Depth 1.8. Turn it with R X `90` and move it to Y `-1.5`, Z `-4.77`.

### 5. Float with its box and arm
1. Add a **UV Sphere**, Radius 1.02, at X 0, Y 4.2, Z 0.05.
2. Add a **Cube** of Size 1 for the box. Scale it to 1.3 × 0.9 × 0.42 and move it to Y 4.2, Z 1.18.
3. Add a thin cylinder as the arm, from the bin to the float.

### 6. Solar panel
1. Add a **Cube** of Size 1. Scale it to 3.4 × 2.2 × 0.04 and move it to Y 4.2, Z 1.6.
2. Tilt it with R X `-8`, so rain runs off.
3. Duplicate it for the frame: a bit larger (3.5 × 2.3 × 0.07) and 0.04 lower.
4. Material: very dark blue, Roughness 0.15. For the cell lines, add a **Brick Texture** to Base Color with Offset 0, two dark blue bricks and grey mortar.

### 7. Copy to three sides
1. Press Shift + C to put the 3D cursor at the centre. Set the pivot point (top bar) to **3D Cursor**.
2. Select the float, box, arm, panel and frame.
3. Press Shift + D, Enter, then R Z `120` Enter. Repeat once for the third side.

### 8. Guard
1. Add a **Torus**: Major Radius 2.4, Minor Radius 0.045, at Z 0.5. Duplicate it to Z `-1.72`.
2. Add one post at X 2.4, Z `-0.61`: a cylinder with Radius 0.035, Depth 2.22.
3. With the pivot still on 3D Cursor, use Shift + D, Enter, R Z `30`, then Shift + R until you have 12 posts.

### 9. Motors and anchor
The motors go under the two front floats. Both push along the Y axis.
1. Ring: add a **Cylinder**, Radius 0.42, Depth 0.48, Cap Fill Type **Nothing**. Turn it with R X `90` and move it to X 3.81, Y -2.2, Z -1.62. Add **Solidify**, Thickness 0.05.
2. Motor: add a **Cylinder**, Radius 0.16, Depth 0.86, with the same rotation and place.
3. Blade: add a **Cube** of Size 1, scale it to 0.13 × 0.03 × 0.3 and turn it with R Z `25`. Move it to X 3.81, Y -2.44, Z -1.38.
4. Select the motor, press Shift + S > **Cursor to Selected**. With the pivot still on 3D Cursor, select the blade and use Shift + D, Enter, R Y `120` Enter. Repeat once for the third blade. Shift + C puts the cursor back.
5. Add a thin cylinder from the float down to the motor.
6. Select all of it, press Shift + D, Enter, then G X `-7.62` Enter for the other side.
7. Anchor: add a **Cone** with Vertices 48, Radius 1 of 0.53 and Depth 0.3 under the rear float, at X 0, Y 4.2, Z -4.8. On the lake it lies on the ground. Join it to the float with a cylinder of Radius 0.03 as the rope.

### 10. Camera of the device
1. Add a small box on a thin mast behind the rear float, at Y 4.75, Z 4.7.
2. Add a Blender **Camera** at the same place, with Rotation X `52`, Z `180` and Field of View 66°.
3. Press Numpad 0 to see what the device sees. Part C uses this view.

### 11. Materials
In the Material tab, click **New** and set the Base Color. Use a few colours only: white shell, orange safety parts, dark pump, green net. For the metal parts, set Metallic to 1.

### 12. Water
Add a large **Circle** with a fill at Z 0. Inset it with I and delete the centre face above the bin. Set the colour to dark teal, Roughness 0.08 and Alpha 0.8.

### 13. Light, camera and image
1. Add a **Sun** (Strength 3) and a large **Area** light on the opposite side.
2. Add a second camera for the main image. Point the view where you want it and press Ctrl + Alt + Numpad 0 to move the camera there.
3. In Render Properties, choose **Cycles**, 128 samples, Denoise on.
4. Press F12, then Alt + S to save.

### 14. Animation
1. Select a bottle at frame 1, put it far from the bin and press **K** > Location.
2. Go to frame 70, move it to the rim and press K again.
3. Go to frame 90, move it into the bag and press K again.
4. Press Space to play it.

## Part C: teach it to see trash

![What the model detects](renders/camera-view.png)

The idea: Blender already knows where every bottle is, so it can make pictures **and** the right answers.
The model learns from those, and real photos are only needed later, to check it.

### 1. Install
Use Python 3.13, because the `bpy` package (Blender as a Python library) needs it.
```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install bpy==5.3.1 numpy pillow
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### 2. Make the pictures
```bash
for i in 1 2 3 4 5 6 7 8; do python vision/make_dataset.py -- data/train 300 $i; done
python vision/make_dataset.py -- data/tune 300 11
python vision/make_dataset.py -- data/test 400 12
for i in 1 2 3; do
  python vision/make_dataset.py -- data/tune 200 2$i
  python vision/make_dataset.py -- data/test 200 3$i
done
python vision/make_dataset.py -- data/unseen 300 13 unseen
```
Every picture gets another water colour, light, sky and waves, so the model learns trash and not one scene.
Half of the pictures have no trash, only leaves, foam and twigs.

### 3. Train
```bash
python vision/train.py data
python vision/show.py data
```
- `tune` sets how sure the model must be before it says "trash": at most 1 % false alarms, because each one costs battery. It needs many pictures without trash, or one odd picture decides the setting.
- `test` gives the final score. The model never sees it before.
- `unseen` holds cups and cartons, which were never in the training pictures. It shows whether the model learned "trash" or only four objects.

### 4. Run it in C
```bash
make -C firmware test
```
`train.py` wrote the model to `firmware/vision_weights.h`. The test runs 16 pictures through the C code and compares every score with Python. It also tests the pump and the moving rules.

**Exercise:** add a new object to `make_object` and `TRAIN_KINDS` in `vision/make_dataset.py`, make new pictures and train again. Does the score on `unseen` go up?

## Part D: watch a fleet

You need Java 21, a C compiler and `make`.

```bash
cd backend
OPERATOR_PASSWORD=demo ./gradlew bootRun
```

1. Open http://127.0.0.1:8080. The first device needs help within seconds.
2. Click a mark on the lake to see that device and its battery.
3. Press **Accept** on an alert. The user is `operator`, the password is `demo`.
4. Press **Crash the intake**. "Waiting in the queue" goes up for 5 seconds and falls back to 0. "Missing" stays at 0.

Now move one:

5. Choose a box, press **Move it** and click another place on the lake. The page says how far it is and how much battery it takes. Watch the pump stay off on the way.
6. Press **Bring it to the pier**. The people there empty the bag within a few minutes on the lake.
7. Press **Add a box** and click the water. It sends its first message within a second.
8. Press **Cut its connection**, then **Move it**. The order comes too late, so the box stays and says so when it is back.

**Exercise:** in `simulator/device.c`, make devices lose their connection more often. Which numbers on the page change, and which must stay at 0?
