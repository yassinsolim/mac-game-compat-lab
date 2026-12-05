extends Node3D
# engine probe: a lit, shadowed grid of spinning cubes built in code.
# prints one SMOKE_DONE json line with the driver that really came up and the frame times.

const WARMUP_FRAMES := 60
const MEASURE_FRAMES := 300
const GRID := 12

var _frame := 0
var _last_usec := 0
var _times := PackedFloat64Array()
var _cubes: Array[MeshInstance3D] = []


func _ready() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = Sky.new()
	env.sky.sky_material = ProceduralSkyMaterial.new()
	var world := WorldEnvironment.new()
	world.environment = env
	add_child(world)

	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, 30, 0)
	sun.shadow_enabled = true
	add_child(sun)

	var cam := Camera3D.new()
	cam.position = Vector3(0, 9, 16)
	add_child(cam)
	cam.look_at(Vector3.ZERO)

	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(40, 40)
	ground.mesh = plane
	ground.position = Vector3(0, -1, 0)
	add_child(ground)

	var box := BoxMesh.new()
	for x in GRID:
		for z in GRID:
			var mat := StandardMaterial3D.new()
			mat.albedo_color = Color.from_hsv(float(x * GRID + z) / (GRID * GRID), 0.7, 0.9)
			mat.metallic = 0.3
			mat.roughness = 0.4
			var cube := MeshInstance3D.new()
			cube.mesh = box
			cube.material_override = mat
			cube.position = Vector3((x - GRID * 0.5) * 1.6, 0, (z - GRID * 0.5) * 1.6)
			add_child(cube)
			_cubes.append(cube)
	print("SMOKE_READY")


func _process(_delta: float) -> void:
	var now := Time.get_ticks_usec()
	for cube in _cubes:
		cube.rotate_y(0.02)
	_frame += 1
	if _frame > WARMUP_FRAMES and _last_usec != 0:
		_times.append((now - _last_usec) / 1000.0)
	_last_usec = now
	if _times.size() >= MEASURE_FRAMES:
		_finish()


func _finish() -> void:
	set_process(false)
	var sorted := _times.duplicate()
	sorted.sort()
	var total := 0.0
	for t in sorted:
		total += t
	var size := DisplayServer.window_get_size()
	var result := {
		"engine": Engine.get_version_info()["string"],
		"os": OS.get_name(),
		"driver": RenderingServer.get_current_rendering_driver_name(),
		"method": RenderingServer.get_current_rendering_method(),
		"adapter": RenderingServer.get_video_adapter_name(),
		"adapter_vendor": RenderingServer.get_video_adapter_vendor(),
		"api_version": RenderingServer.get_video_adapter_api_version(),
		"width": size.x,
		"height": size.y,
		"frames": sorted.size(),
		"p50_ms": snappedf(sorted[int(sorted.size() * 0.5)], 0.001),
		"p95_ms": snappedf(sorted[int(sorted.size() * 0.95)], 0.001),
		"max_ms": snappedf(sorted[sorted.size() - 1], 0.001),
		"mean_ms": snappedf(total / sorted.size(), 0.001),
	}
	print("SMOKE_DONE ", JSON.stringify(result))
	get_tree().quit()
