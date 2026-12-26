# Enclosure assembly animation

[View the five-second movie](Tracker_Assembly.mp4) · [Open the Blender project](Tracker_Assembly.blend) · [Print meshes](../hardware/print/chest)

The sequence shows the chest shell, electronics, fasteners and lid coming together over 120 frames at 24 fps. The shell comes from the 148 mm STL exports. Internal parts and wiring illustrate the layout. Use the [hardware notes](../hardware/README.md) for component and pin information.

To rebuild, work in a disposable copy of this directory with the same relative path to `hardware/print/chest`. The scripts write to the scene and movie filenames in their own directory. Use Blender 5.2, Python with NumPy and SciPy for the sound effects, and OpenCV for the optional video check. The commands assume `blender` is on PATH.

```powershell
python sound.py
blender --background --factory-startup --python-exit-code 1 --python build.py -- final
blender --background --factory-startup --python-exit-code 1 --python wide.py
blender --background --factory-startup --python-exit-code 1 --python encode.py
python check.py
```

`build.py` loads the stage, electronics, hardware and motion modules. `wide.py` reframes frames 53–76. `encode.py` uses that replacement range, combines the frames with the generated effects and writes the MP4. `pack.py` is retained as a production utility for a scene without an existing audio strip. Running it again on an already packed scene can duplicate the strip.
