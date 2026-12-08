import pytest

from tafor.core.geometry.algorithm import geod
from tafor.core.geometry.sketch import (
    CircleSketch, CorridorSketch, EntireSketch, LineSketch, PathSketch,
    PolygonSketch, RectangularSketch,
)


BOUNDARIES = [(109.0, 19.0), (112.0, 19.0), (112.0, 21.0), (109.0, 21.0)]


def log_signals(sketch):
    events = []
    sketch.changed.connect(lambda: events.append('changed'))
    sketch.finished.connect(lambda: events.append('finished'))
    return events


def test_polygon_sketch_geometry():
    sketch = PolygonSketch('initial')
    assert not sketch

    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((111.0, 21.0))

    assert sketch
    assert not sketch.done
    assert sketch.geometry()['geometries'] == [
        {'type': 'LineString', 'coordinates': [(110.0, 20.0), (111.0, 21.0)]}
    ]

    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])

    assert sketch.done
    assert sketch.geometry()['geometries'][0]['type'] == 'Polygon'


def test_line_sketch_restore_geometry():
    sketch = LineSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])

    assert sketch.done
    assert sketch.geometry()['geometries'] == [
        {'type': 'Polygon', 'coordinates': [(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)]}
    ]


def test_circle_sketch_rounds_radius_to_deviation():
    sketch = CircleSketch('initial')
    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((110.0, 20.05))

    assert sketch.done
    assert sketch.radius == 5000

    geometries = sketch.geometry()['geometries']
    assert geometries[0]['type'] == 'Polygon'
    assert geometries[1] == {'type': 'Point', 'coordinates': [110.0, 20.0]}


def test_circle_sketch_restore_and_feature():
    sketch = CircleSketch('initial')
    sketch.restore(center=(110.0, 20.0), radius=30)

    assert sketch.done
    assert sketch.radius == 30000
    assert sketch.feature()['properties'] == {'radius': 30, 'location': 'initial'}


def test_rectangular_sketch_restore_geometry():
    sketch = RectangularSketch('initial')
    assert sketch.geometry()['geometries'] == []

    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])

    assert sketch.done
    assert sketch.geometry()['geometries'][0]['type'] == 'Polygon'


def test_entire_sketch_geometry():
    sketch = EntireSketch('initial')
    assert sketch.geometry()['geometries'] == []

    sketch.restore(boundaries=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])

    assert sketch.done
    assert sketch.geometry()['geometries'][0]['type'] == 'Polygon'


def test_feature_is_available_on_every_sketch():
    sketch = PolygonSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])

    feature = sketch.feature()

    assert feature['type'] == 'Feature'
    assert feature['properties'] == {'location': 'initial'}
    assert feature['geometry']['geometries'][0]['type'] == 'Polygon'


def test_done_sketch_ignores_further_points():
    circle = CircleSketch('initial')
    circle.restore(center=(110.0, 20.0), radius=30)
    circle.addPoint((111.0, 21.0))
    assert len(circle.coordinates) == 2

    rectangular = RectangularSketch('initial')
    rectangular.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])
    rectangular.addPoint((113.0, 22.0))
    assert len(rectangular.coordinates) == 3


def test_path_sketch_remove_point_falls_back_to_base_editable_coordinates():
    sketch = PathSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0)])

    sketch.removePoint()

    assert sketch.coordinates == [(110.0, 20.0), (111.0, 21.0)]
    assert not sketch.done


def test_signal_order_on_lifecycle():
    sketch = PolygonSketch('initial')
    events = log_signals(sketch)

    sketch.addPoint((110.0, 20.0))
    assert events == ['changed']

    events.clear()
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])
    assert events == ['finished', 'changed']

    events.clear()
    sketch.clear()
    assert events == ['finished', 'changed']
    assert not sketch


def test_sketches_do_not_share_signals():
    a = PolygonSketch('initial')
    b = PolygonSketch('final')
    events = log_signals(a)

    b.addPoint((110.0, 20.0))
    assert events == []

    a.addPoint((110.0, 20.0))
    assert events == ['changed']


def test_circle_sketch_resize_grows_and_shrinks_by_one_deviation():
    sketch = CircleSketch('initial')
    sketch.restore(center=(110.0, 20.0), radius=30)
    events = log_signals(sketch)

    sketch.resize(2)

    assert sketch.radius == 40000
    assert sketch.coordinates[-1] == pytest.approx(
        list(geod.fwd(sketch.coordinates[0], 0, 40000)))
    assert events == ['changed']

    events.clear()
    sketch.resize(-1)

    assert sketch.radius == 35000
    assert events == ['changed']


def test_circle_sketch_refuses_to_shrink_below_four_deviations():
    sketch = CircleSketch('initial')
    sketch.restore(center=(110.0, 20.0), radius=5)
    events = log_signals(sketch)

    sketch.resize(-1)

    assert sketch.radius == 5000
    assert events == []


def test_circle_sketch_ignores_resize_before_it_is_done():
    sketch = CircleSketch('initial')
    events = log_signals(sketch)

    sketch.resize(1)

    assert sketch.radius == 0
    assert events == []


def test_corridor_sketch_resize_moves_the_half_width():
    sketch = CorridorSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 20.0)], radius=20)
    events = log_signals(sketch)
    assert sketch.done
    assert sketch.radius == 10000

    sketch.resize(1)

    assert sketch.radius == 15000
    assert events == ['changed']

    events.clear()
    sketch.resize(-1)

    assert sketch.radius == 10000
    assert events == ['changed']


def test_corridor_sketch_refuses_to_shrink_past_the_deviation():
    sketch = CorridorSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 20.0)], radius=10)
    events = log_signals(sketch)
    assert sketch.radius == 5000

    sketch.resize(-1)

    assert sketch.radius == 5000
    assert events == []


def test_corridor_sketch_ignores_resize_before_it_is_done():
    sketch = CorridorSketch('initial')
    sketch.coordinates = [(110.0, 20.0), (111.0, 20.0)]
    events = log_signals(sketch)

    sketch.resize(1)

    assert sketch.radius == 0
    assert events == []


def test_corridor_sketch_clip_keeps_the_part_inside_the_boundaries():
    sketch = CorridorSketch('initial')
    sketch.coordinates = [(108.0, 19.5), (110.0, 20.0), (111.5, 20.5)]
    events = log_signals(sketch)

    sketch.clip(BOUNDARIES)

    assert sketch.done
    assert sketch.radius == 5000
    assert len(sketch.coordinates) == 3
    assert events == ['finished', 'changed']


def test_corridor_sketch_clip_discards_a_route_outside_the_boundaries():
    sketch = CorridorSketch('initial')
    sketch.coordinates = [(108.0, 20.0), (108.2, 20.0)]
    events = log_signals(sketch)

    sketch.clip(BOUNDARIES)

    assert not sketch.done
    assert sketch.radius == 0
    assert sketch.coordinates == []
    assert events == ['changed']


def test_corridor_sketch_clip_is_ignored_once_it_is_done():
    sketch = CorridorSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 20.0)], radius=10)
    events = log_signals(sketch)

    sketch.clip(BOUNDARIES)

    assert sketch.radius == 5000
    assert events == []


def test_circle_sketch_remove_point_undoes_the_circle_then_the_centre():
    sketch = CircleSketch('initial')
    sketch.restore(center=(110.0, 20.0), radius=30)
    events = log_signals(sketch)

    sketch.removePoint()

    assert not sketch.done
    assert sketch.radius == 0
    assert sketch.coordinates == [(110.0, 20.0)]
    assert events == ['changed']

    events.clear()
    sketch.removePoint()

    assert sketch.coordinates == []
    assert events == ['changed']


def test_corridor_sketch_remove_point_undoes_the_corridor_then_the_route():
    sketch = CorridorSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 20.0)], radius=10)
    events = log_signals(sketch)

    sketch.removePoint()

    assert not sketch.done
    assert sketch.radius == 0
    assert sketch.coordinates == [(110.0, 20.0), (111.0, 20.0)]
    assert events == ['changed']

    events.clear()
    sketch.removePoint()

    assert sketch.coordinates == [(110.0, 20.0)]
    assert events == ['changed']


def test_rectangular_sketch_remove_point_clears_the_box():
    sketch = RectangularSketch('initial')
    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((111.0, 21.0))
    events = log_signals(sketch)

    sketch.removePoint()

    assert sketch.coordinates == []
    assert not sketch.done
    assert events == ['changed']


def test_circle_sketch_add_point_uses_a_preset_radius():
    sketch = CircleSketch('initial')
    sketch.radius = 30000
    events = log_signals(sketch)

    sketch.addPoint((110.0, 20.0))

    assert sketch.done
    assert sketch.radius == 30000
    assert len(sketch.coordinates) == 2
    assert events == ['finished', 'changed']


def test_rectangular_sketch_clip_finishes_the_polygon():
    sketch = RectangularSketch('initial')
    sketch.addPoint((109.5, 19.5))
    sketch.addPoint((111.0, 20.5))
    events = log_signals(sketch)

    sketch.clip(BOUNDARIES)

    assert sketch.done
    assert len(sketch.coordinates) == 5
    assert events == ['finished', 'changed']
    assert sketch.geometry()['geometries'][0]['type'] == 'Polygon'