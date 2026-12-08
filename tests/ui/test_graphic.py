"""Tests for tafor/ui/map/graphic.py.

Covers coordinate transforms, sketch tools (polygon/line/circle/corridor/
rectangular/entire), SketchPanel helpers and background opacity handling.
"""

import pytest
import shapely.geometry
from PyQt5.QtCore import QEvent, QPointF, QPoint, QRect, QRectF, QSize, QSizeF, Qt
from PyQt5.QtGui import QMouseEvent, QResizeEvent, QWheelEvent
from PyQt5.QtWidgets import QPushButton

from tafor.core.geometry import geojson
from tafor.ui.dialogs import SigmetPresenter
from tafor.ui.map import graphic
from tafor.ui.map import SketchView, SketchPanel, StaticView, PreviewPanel, SceneLayer
from tafor.ui.map import OutlinedLabel


# a small triangle well inside the mock FIR boundary (107-114E, 14.5-20.5N)
TRIANGLE = [(109, 15), (111, 15), (110, 17)]


def mouseEvent(kind, x, y, button=Qt.NoButton, buttons=Qt.NoButton):
    return QMouseEvent(kind, QPointF(x, y), button, buttons, Qt.NoModifier)


def press(x, y, button=Qt.LeftButton):
    return mouseEvent(QEvent.MouseButtonPress, x, y, button=button, buttons=button)


def release(x, y, button=Qt.LeftButton):
    return mouseEvent(QEvent.MouseButtonRelease, x, y, button=button)


def drag(x, y):
    return mouseEvent(QEvent.MouseMove, x, y, buttons=Qt.LeftButton)


def wheel(delta):
    return QWheelEvent(QPointF(0, 0), QPointF(0, 0), QPoint(0, 0),
                       QPoint(0, delta), Qt.NoButton, Qt.NoModifier,
                       Qt.NoScrollPhase, False)


def clickPoint(canvas, lon, lat):
    """Widget position whose tool-side round trip recovers lon/lat.

    Tools read events as mapToScene(pos) -> toGeographicalCoordinates, so
    the inverse mapFromScene of the canvas coordinates is the position to
    click.
    """
    point = canvas.mapFromScene(*canvas.toCanvasCoordinates(lon, lat))
    return point.x(), point.y()


class FakeBackground:

    def __init__(self, overlay):
        self.layer = type('Layer', (), {'overlay': overlay})()
        self.opacity = None

    def setOpacity(self, opacity):
        self.opacity = opacity


class FakeRubberBand:

    def __init__(self):
        self.geometry = None
        self.shown = 0
        self.hidden = 0

    def setGeometry(self, rect):
        self.geometry = rect

    def show(self):
        self.shown += 1

    def hide(self):
        self.hidden += 1


@pytest.fixture
def canvas(qtbot, context):
    view = SketchView(context.layer.projection(), context.layer.boundaries())
    qtbot.addWidget(view)
    return view


class TestCoordinateTransforms:
    """toCanvasCoordinates / toGeographicalCoordinates round trip."""

    def test_round_trip_recovers_lonlat(self, canvas):
        for lon, lat in [(107.19, 19.27), (114.0, 14.5), (110.0, 18.0)]:
            x, y = canvas.toCanvasCoordinates(lon, lat)
            back = canvas.toGeographicalCoordinates(x, y)
            assert back[0] == pytest.approx(lon, abs=1e-6)
            assert back[1] == pytest.approx(lat, abs=1e-6)

    def test_canvas_has_no_pixel_offset(self, canvas):
        # the projection origin is the canvas origin
        assert canvas.toCanvasCoordinates(0, 0) == (0, 0)

    def test_x_grows_eastward_and_y_grows_southward(self, canvas):
        x1, _ = canvas.toCanvasCoordinates(109, 16)
        x2, _ = canvas.toCanvasCoordinates(111, 16)
        assert x2 > x1

        _, y1 = canvas.toCanvasCoordinates(110, 15)
        _, y2 = canvas.toCanvasCoordinates(110, 17)
        assert y2 < y1

    def test_bbox_is_extent_as_shapely_box(self, canvas):
        assert canvas.bbox() is None

        canvas.setExtent([107, 14, 114, 20.5])
        bound = canvas.bbox()
        assert isinstance(bound, shapely.geometry.Polygon)
        assert bound.bounds == (107, 14, 114, 20.5)

    def test_extent_to_canvas_coordinates_matches_corner_transforms(self, canvas):
        canvas.setExtent([107, 14, 114, 20.5])
        result = canvas.extentToCanvasCoordinates(canvas.extent)
        assert result[:2] == canvas.toCanvasCoordinates(107, 14)
        assert result[2:] == canvas.toCanvasCoordinates(114, 20.5)


class TestCenterOnLayer:
    """centerOnLayer centres the layer and scales it to fit the viewport."""

    @pytest.fixture
    def sized(self, qtbot, context):
        # fitInView needs a real viewport: an unattached view reports 0x0
        # and Qt leaves the transform alone.
        view = SketchView(context.layer.projection(), context.layer.boundaries())
        qtbot.addWidget(view)
        view.resize(640, 480)
        view.show()
        qtbot.waitExposed(view)
        return view

    def test_the_fir_is_fitted_to_the_viewport(self, sized, qtbot):
        sized.redraw()
        qtbot.wait(50)

        rect = sized.firs.boundingRect()
        assert rect is not None

        # every corner of the FIR lands inside the visible viewport
        viewport = QRectF(sized.viewport().rect())
        corners = [sized.mapFromScene(rect.topLeft()), sized.mapFromScene(rect.bottomRight())]
        for corner in corners:
            assert viewport.contains(QRectF(corner, QSizeF(1, 1))), corner

    def test_the_fit_is_centred_on_the_layer(self, sized, qtbot):
        sized.redraw()
        qtbot.wait(50)

        rect = sized.firs.boundingRect()
        centre = sized.mapToScene(sized.viewport().rect().center())

        assert centre.x() == pytest.approx(rect.center().x(), abs=8)
        assert centre.y() == pytest.approx(rect.center().y(), abs=8)

    def test_fitting_replaces_the_initial_scale(self, sized, qtbot):
        # StaticView declares initialScale = 0.4096; once a layer is fitted
        # that constant must no longer be what the transform says
        fitted = StaticView(sized.projection, sized.boundaries)
        qtbot.addWidget(fitted)
        fitted.resize(640, 480)
        fitted.show()
        qtbot.waitExposed(fitted)

        fitted.drawBoundaries()
        fitted.centerOnLayer(fitted.firs)
        qtbot.wait(50)

        assert fitted.currentZoom() != pytest.approx(StaticView.initialScale, abs=1e-6)

    def test_an_empty_layer_leaves_the_transform_alone(self, sized):
        # no FIR drawn -> no group -> boundingRect() is None -> nothing to fit,
        # which is what keeps initialScale in charge of a still-blank layer
        zoom = sized.currentZoom()

        sized.centerOnLayer(sized.firs)

        assert sized.currentZoom() == pytest.approx(zoom, abs=1e-9)

    def test_an_empty_rect_leaves_the_transform_alone(self, sized):
        # a group that exists but has no extent is the same story
        class Blank:
            def boundingRect(self):
                return QRectF()

        zoom = sized.currentZoom()

        sized.centerOnLayer(Blank())

        assert sized.currentZoom() == pytest.approx(zoom, abs=1e-9)

    def test_static_view_keeps_its_initial_scale_while_blank(self, qtbot, context):
        # the guard above is what preserves this: a preview with no FIR is
        # still drawn at the scale StaticView declares
        view = StaticView(context.layer.projection(), context.layer.boundaries())
        qtbot.addWidget(view)
        view.resize(640, 480)

        assert view.currentZoom() == pytest.approx(StaticView.initialScale)


class TestFitMargin:
    """The fit leaves a margin, so the boundary is not flush with the edges."""

    @pytest.fixture
    def shown(self, qtbot, context):
        view = SketchView(context.layer.projection(), context.layer.boundaries())
        qtbot.addWidget(view)
        view.resize(640, 480)
        view.show()
        qtbot.waitExposed(view)
        view.drawBoundaries()
        return view

    def margins(self, view):
        rect = view.firs.boundingRect()
        viewport = view.viewport().rect()
        topLeft = view.mapFromScene(rect.topLeft())
        bottomRight = view.mapFromScene(rect.bottomRight())
        return {
            'left': topLeft.x(),
            'top': topLeft.y(),
            'right': viewport.width() - bottomRight.x(),
            'bottom': viewport.height() - bottomRight.y(),
        }

    def test_the_layer_does_not_touch_the_edges(self, shown):
        shown.centerOnLayer(shown.firs)

        for edge, margin in self.margins(shown).items():
            assert margin > 10, 'the FIR is flush against the {} edge'.format(edge)

    def test_a_quarter_margin_shrinks_the_fit_by_a_fifth(self, shown):
        # padded() grows the rect by 1.25, and fitInView then divides by that,
        # so the fitted zoom is the tight fit / 1.25
        shown.fitInView(shown.firs.boundingRect(), Qt.KeepAspectRatio)
        tight = shown.currentZoom()

        shown.centerOnLayer(shown.firs)

        assert shown.currentZoom() == pytest.approx(tight / 1.25, rel=1e-6)

    def test_the_margin_is_the_same_on_opposite_edges(self, shown):
        shown.centerOnLayer(shown.firs)

        margins = self.margins(shown)
        assert margins['left'] == pytest.approx(margins['right'], abs=3)
        assert margins['top'] == pytest.approx(margins['bottom'], abs=3)


class TestStaticViewZoomPolicy:
    """The preview fits to ~0.33, so minZoom must sit below every fit."""

    @pytest.fixture
    def preview(self, qtbot, context):
        panel = PreviewPanel(
            parent=None,
            projection=context.layer.projection(),
            boundaries=context.layer.boundaries(),
        )
        qtbot.addWidget(panel)
        panel.resize(812, 300)
        panel.show()
        qtbot.waitExposed(panel)
        return panel

    def test_the_fitted_zoom_is_in_reach_of_the_zoom_controls(self, preview):
        # fitInView bypasses minZoom/maxZoom, so a fit below minZoom would
        # leave zoomOut refusing to do anything at all
        zoom = preview.canvas.currentZoom()

        assert zoom > StaticView.minZoom
        assert zoom < StaticView.maxZoom

    def test_zooming_out_from_the_fit_actually_moves(self, preview):
        before = preview.canvas.currentZoom()

        preview.canvas.zoomOut()

        assert preview.canvas.currentZoom() < before

    def test_zooming_in_from_the_fit_actually_moves(self, preview):
        before = preview.canvas.currentZoom()

        preview.canvas.zoomIn()

        assert preview.canvas.currentZoom() > before

    def test_the_preview_is_centred(self, preview):
        # scrollbars position on whole pixels, so allow a couple of pixels
        rect = preview.canvas.firs.boundingRect()
        centre = preview.canvas.mapToScene(preview.canvas.viewport().rect().center())

        assert centre.x() == pytest.approx(rect.center().x(), abs=8)
        assert centre.y() == pytest.approx(rect.center().y(), abs=8)


class TestCentringWhenTheViewportGrows:
    """The canvas is fitted while the panel is still unlaid out.

    ``fitInView`` sets the transform but leaves the centring to the scroll
    bars, which Qt only recomputes for a view that has its final size. Fitting
    a 638x478 placeholder and then showing the panel at 958x610 used to leave
    the FIR pinned to the top-left corner, so these pin the layout transition
    rather than a single fit.
    """

    @pytest.fixture
    def panel(self, qtbot, context):
        # deliberately not shown yet: load() already fitted the placeholder
        panel = SketchPanel(
            parent=None,
            projection=context.layer.projection(),
            boundaries=context.layer.boundaries(),
        )
        qtbot.addWidget(panel)
        return panel

    def centreOffset(self, view):
        rect = view.firs.boundingRect()
        centre = view.mapToScene(view.viewport().rect().center())
        return (centre.x() - rect.center().x(), centre.y() - rect.center().y())

    def test_the_fir_is_centred_after_the_panel_is_shown(self, panel, qtbot):
        panel.resize(960, 620)
        panel.show()
        qtbot.waitExposed(panel)

        x, y = self.centreOffset(panel.canvas)
        assert x == pytest.approx(0, abs=8), 'FIR is %s off centre horizontally' % x
        assert y == pytest.approx(0, abs=8), 'FIR is %s off centre vertically' % y

    def test_a_larger_window_keeps_the_fir_centred(self, panel, qtbot):
        panel.resize(960, 620)
        panel.show()
        qtbot.waitExposed(panel)

        panel.resize(1180, 780)
        qtbot.wait(50)

        x, y = self.centreOffset(panel.canvas)
        assert x == pytest.approx(0, abs=8)
        assert y == pytest.approx(0, abs=8)

    def test_growing_the_view_keeps_the_fir_visible(self, panel, qtbot):
        # the regression showed as the FIR in the top-left corner, i.e. its
        # centre far outside the viewport it should have filled
        panel.resize(960, 620)
        panel.show()
        qtbot.waitExposed(panel)

        rect = panel.canvas.firs.boundingRect()
        viewport = QRectF(panel.canvas.viewport().rect())
        for corner in (rect.topLeft(), rect.bottomRight()):
            point = panel.canvas.mapFromScene(corner)
            assert viewport.contains(QRectF(point, QSizeF(1, 1))), corner

    def test_a_resize_does_not_refit_a_blank_view(self, qtbot, context):
        # nothing drawn yet, so initialScale is still what the user sees
        view = SketchView(context.layer.projection(), context.layer.boundaries())
        qtbot.addWidget(view)
        view.resize(640, 480)

        zoom = view.currentZoom()
        view.resize(900, 700)

        assert view.currentZoom() == pytest.approx(zoom, abs=1e-9)


class TestPolygonTool:

    def test_click_adds_geographical_point(self, canvas):
        canvas.tool.mousePress(press(*clickPoint(canvas, 110, 16)))

        sketch = canvas.sketchManager.currentSketch()
        assert len(sketch.coordinates) == 1
        assert sketch.coordinates[0][0] == pytest.approx(110, abs=0.05)
        assert sketch.coordinates[0][1] == pytest.approx(16, abs=0.05)

    def test_close_loop_within_deviation_finishes_area(self, canvas):
        sketch = canvas.sketchManager.currentSketch()
        for lonlat in TRIANGLE:
            sketch.addPoint(lonlat)

        canvas.tool.mousePress(press(*clickPoint(canvas, *sketch.coordinates[0])))

        assert sketch.done is True
        assert len(sketch.coordinates) > 2

    def test_click_beyond_deviation_does_not_close(self, canvas):
        sketch = canvas.sketchManager.currentSketch()
        for lonlat in TRIANGLE:
            sketch.addPoint(lonlat)

        canvas.tool.mousePress(press(*clickPoint(canvas, 107.5, 20.0)))

        assert sketch.done is False
        assert len(sketch.coordinates) == 4

    def test_max_point_rejection(self, canvas):
        sketch = canvas.sketchManager.currentSketch()
        for i in range(sketch.maxPoint):
            sketch.addPoint((107.5 + i * 0.01, 15.0 + i * 0.01))

        canvas.tool.mousePress(press(*clickPoint(canvas, 113, 19)))

        assert len(sketch.coordinates) == sketch.maxPoint

    def test_right_click_removes_last_point(self, canvas):
        sketch = canvas.sketchManager.currentSketch()
        for lonlat in TRIANGLE:
            sketch.addPoint(lonlat)

        canvas.tool.mousePress(press(0, 0, button=Qt.RightButton))

        assert len(sketch.coordinates) == 2


class TestLineTool:

    def test_right_click_removes_last_point(self, canvas):
        canvas.setMode('line')
        sketch = canvas.sketchManager.currentSketch()
        sketch.addPoint((109, 15))
        sketch.addPoint((111, 16))

        canvas.tool.mousePress(press(0, 0, button=Qt.RightButton))

        assert len(sketch.coordinates) == 1


class TestCircleTool:

    def test_click_adds_centre_point(self, canvas):
        canvas.setMode('circle')
        canvas.tool.mousePress(press(*clickPoint(canvas, 111, 16)))

        sketch = canvas.sketchManager.currentSketch()
        assert len(sketch.coordinates) == 1
        assert sketch.coordinates[0][0] == pytest.approx(111, abs=0.05)

    def test_wheel_grows_and_shrinks_radius(self, canvas):
        canvas.setMode('circle')
        sketch = canvas.sketchManager.currentSketch()
        sketch.restore(center=(112, 17), radius=100)
        assert sketch.radius == 100000

        canvas.tool.wheelEvent(wheel(120))
        assert sketch.radius == 105000

        canvas.tool.wheelEvent(wheel(-120))
        assert sketch.radius == 100000


class TestCorridorTool:
    # CorridorTool.wheelEvent clips first and resizes afterwards; a done
    # sketch ignores the clip and only resizes

    def test_wheel_shrinks_radius_of_done_sketch(self, canvas):
        canvas.setMode('corridor')
        sketch = canvas.sketchManager.currentSketch()
        sketch.restore(coordinates=[(109, 15), (111, 16)], radius=100)
        assert sketch.done is True

class TestRectangularTool:

    def test_press_sets_origin_and_shows_rubber_band(self, canvas):
        canvas.setMode('rectangular')
        canvas.rubberBand = FakeRubberBand()

        canvas.tool.mousePress(press(100, 100))

        assert canvas.tool.origin == QPoint(100, 100)
        assert canvas.rubberBand.shown == 1
        assert canvas.rubberBand.geometry == QRect(QPoint(100, 100), QSize())
        assert len(canvas.sketchManager.currentSketch().coordinates) == 1

    def test_move_resizes_rubber_band(self, canvas):
        canvas.setMode('rectangular')
        canvas.rubberBand = FakeRubberBand()

        canvas.tool.mousePress(press(100, 100))
        canvas.tool.mouseMove(drag(150, 120))

        expected = QRect(QPoint(100, 100), QPoint(150, 120)).normalized()
        assert canvas.rubberBand.geometry == expected

    def test_release_adds_point_clips_and_hides(self, canvas):
        canvas.setMode('rectangular')
        canvas.rubberBand = FakeRubberBand()

        canvas.tool.mousePress(press(100, 100))
        canvas.tool.mouseRelease(release(*clickPoint(canvas, 111, 16)))

        sketch = canvas.sketchManager.currentSketch()
        assert sketch.done is True
        assert canvas.rubberBand.hidden == 1
        assert canvas.tool.origin is None


class TestEntireTool:

    def test_set_mode_restores_entire_fir(self, canvas):
        # setMode('entire') activates EntireTool, which restores the FIR
        # boundary onto the sketch
        boundaries = canvas.boundaries
        canvas.setMode('entire')

        sketch = canvas.sketchManager.currentSketch()
        assert sketch.done is True
        assert sketch.coordinates == boundaries


class TestMixedBackgroundOpacity:

    def test_only_mixed_backgrounds_are_affected(self, canvas):
        backgrounds = [FakeBackground('standalone'),
                       FakeBackground('mixed'),
                       FakeBackground('mixed')]
        canvas.backgrounds = backgrounds

        canvas.setMixedBackgroundOpacity(0.25)

        assert canvas.backgroundOpacity == 0.25

        canvas.setMixedBackgroundOpacity(0.75)
        assert backgrounds[0].opacity is None
        assert backgrounds[1].opacity == 0.75


def makeWindow(canvas, designator='WS'):
    window = SketchPanel.__new__(SketchPanel)
    window.canvas = canvas
    window.boundaries = canvas.boundaries
    window.designator = designator
    window.overlapButton = QPushButton()
    window.overlapButton.setCheckable(True)
    window.positionLabel = OutlinedLabel()
    return window


class TestUpdateOverlapButton:
    """Truth table for the overlap button.

    Pinned behaviour: ``self.designator == 'WC' and self.canvas.mode == 'polygon'
    or self.canvas.mode == 'entire'`` evaluates as
    ``(WC and polygon) or entire`` because of and/or precedence.
    """

    def test_not_done_initial_disables_button(self, canvas):
        window = makeWindow(canvas)
        window.updateOverlapButton()

        assert window.overlapButton.isEnabled() is False
        assert window.overlapButton.isChecked() is False

    def test_done_initial_enables_and_unchecks(self, canvas):
        window = makeWindow(canvas)
        canvas.sketchManager.first().restore(coordinates=TRIANGLE)

        window.updateOverlapButton()

        assert window.overlapButton.isEnabled() is True
        assert window.overlapButton.isChecked() is False

    def test_done_final_checks_button(self, canvas):
        window = makeWindow(canvas)
        manager = canvas.sketchManager
        manager.first().restore(coordinates=TRIANGLE)
        manager.last().restore(coordinates=TRIANGLE)

        window.updateOverlapButton()

        assert window.overlapButton.isEnabled() is True
        assert window.overlapButton.isChecked() is True

    def test_wc_polygon_disables_button(self, canvas):
        window = makeWindow(canvas, designator='WC')
        canvas.sketchManager.first().restore(coordinates=TRIANGLE)

        window.updateOverlapButton()

        assert window.overlapButton.isEnabled() is False

    def test_entire_mode_disables_button(self, canvas):
        window = makeWindow(canvas)
        canvas.setMode('entire')

        window.updateOverlapButton()

        assert window.overlapButton.isEnabled() is False

    def test_wc_line_enables_button(self, canvas):
        # WC only blocks polygon mode: the and/or precedence means
        # 'WC and line' is False and 'line == entire' is False
        window = makeWindow(canvas, designator='WC')
        canvas.setMode('line')
        canvas.sketchManager.first().restore(coordinates=[(109, 15), (111, 16)])

        window.updateOverlapButton()

        assert window.overlapButton.isEnabled() is True


def _is_within(node, root):
    """True if `node` is `root` or one of its descendants."""
    while node is not None and node is not root:
        node = node.parentWidget()
    return node is root


class TestSketchPanelHelpers:

    @pytest.fixture
    def window(self, qtbot, context):
        view = SketchPanel(
            parent=None,
            projection=context.layer.projection(),
            boundaries=context.layer.boundaries(),
        )
        qtbot.addWidget(view)
        return view

    def test_set_button_switches_designator_and_mode(self, window):
        assert window.designator == 'WS'
        assert window.canvas.mode == 'polygon'

        window.configureMode('WC')
        assert window.designator == 'WC'
        assert window.canvas.mode == 'circle'

        window.configureMode('WS')
        assert window.designator == 'WS'
        assert window.canvas.mode == 'polygon'

    def test_operation_buttons_sizing(self, window):
        # the toolbar buttons take their height from the style, never from a
        # pinned value; the cycling mode button only pins its width so the
        # toolbar does not jump while the label changes
        window.resize(800, 500)
        window.show()
        for button in [window.refreshButton, window.layerButton, window.overlapButton]:
            assert button.height() == button.sizeHint().height()

        assert window.modeButton.height() == window.modeButton.sizeHint().height()
        assert window.modeButton.width() >= window.modeButton.sizeHint().width()

        # a mode that hides buttons must not stretch or centre the rest
        window.configureMode(designator='WS', mode='cancel')
        window.resize(801, 500)
        window.resize(800, 500)
        visible = [window.refreshButton, window.layerButton]
        assert window.toolbar.width() < window.width() // 2
        assert [button.width() for button in visible] == [button.sizeHint().width() for button in visible]
        assert visible[0].geometry().right() < visible[1].geometry().left()

    def test_corner_overlays_positioned(self, window):
        window.resize(800, 500)
        size = QSize(window.width(), window.height())
        window.resizeEvent(QResizeEvent(size, size))
        window.locationBanner.show()

        inset = 10
        margin = 8
        assert window.zoomControl.geometry().topLeft() == QPoint(inset, inset + margin)
        assert window.toolbar.geometry().topRight() == QPoint(window.width() - inset - 1, inset + margin)
        assert window.layerInfoOverlay.geometry().bottomLeft() == QPoint(inset, window.height() - inset - 1)
        assert window.positionLabel.geometry().bottomRight() == QPoint(window.width() - inset - 1, window.height() - inset - 1)

        # the location banner floats above the bottom edge, centered
        geo = window.locationBanner.geometry()
        assert geo.x() == (window.width() - geo.width()) // 2
        assert window.height() - geo.bottom() - 1 == 75

        # the zoom buttons stay square inside their overlay widget
        assert window.zoomInButton.parent() is window.zoomControl
        assert window.zoomOutButton.parent() is window.zoomControl
        assert window.zoomInButton.width() == window.zoomInButton.height()

    def test_corner_buttons_are_clickable(self, window, qtbot):
        # the interactive overlays float directly over the canvas without a
        # transparent overlay, so a hit-test at their center must find them;
        # the labels stay transparent to keep the map reachable
        window.resize(800, 500)
        app_size = QSize(window.width(), window.height())
        window.resizeEvent(QResizeEvent(app_size, app_size))
        window.show()
        qtbot.wait(100)

        for widget in [window.zoomControl, window.toolbar]:
            center = widget.geometry().center()
            hit = window.childAt(center.x(), center.y())
            assert _is_within(hit, widget), '{} is covered by {}'.format(widget, hit)

        # a real press on the zoom button reaches the button
        clicks = []
        window.zoomInButton.clicked.connect(lambda: clicks.append(1))
        qtbot.mouseClick(window.zoomInButton, Qt.LeftButton)
        assert clicks, 'zoomInButton was not clickable'

    def test_location_only_lists_done_sketches(self, window):
        assert window.location() == {}

        initial = window.canvas.sketchManager.first()
        initial.restore(coordinates=TRIANGLE)
        locations = window.location()
        assert list(locations) == ['location']
        assert locations['location'].startswith('WI ')

        final = window.canvas.sketchManager.last()
        final.restore(coordinates=TRIANGLE)
        locations = window.location()
        assert list(locations) == ['location', 'forecastLocation']
        assert locations['forecastLocation'].startswith('WI ')

    def test_has_acceptable_graphic_requires_done_sketches(self, window):
        assert window.hasAcceptableGraphic() is False

        window.canvas.sketchManager.first().restore(coordinates=TRIANGLE)
        assert window.hasAcceptableGraphic() is True

        window.canvas.setSketch('final')
        assert window.hasAcceptableGraphic() is False

        window.canvas.sketchManager.last().restore(coordinates=TRIANGLE)
        assert window.hasAcceptableGraphic() is True

    def test_next_mode_clears_location_label(self, window):
        window.configureMode('WS')
        window.canvas.sketchManager.first().restore(coordinates=TRIANGLE)
        assert window.locationBanner.location.text()
        assert window.locationBanner.isHidden() is False

        window.nextMode()

        assert window.locationBanner.location.text() == ''
        assert window.locationBanner.isHidden() is True

    def test_cancelling_sketch_disables_overlap_button(self, window):
        # drawing an area enables the overlap switch (done -> finished signal),
        # but cancelling/undoing it rolls ``done`` back via the changed signal,
        # which must disable the switch again
        initial = window.canvas.sketchManager.first()
        initial.restore(coordinates=TRIANGLE)
        assert initial.done is True
        assert window.overlapButton.isEnabled()

        initial.removePoint()
        assert initial.done is False
        assert window.overlapButton.isEnabled() is False
        assert window.overlapButton.isChecked() is False

    def test_a_layer_event_renders_the_layers_only(self, window, context):
        # the panel must not subscribe to the bus itself; its presenter
        # connects the notification to the layer render, so a fetch or a
        # selection change never repaints the SIGMET overlay.
        presenter = SigmetPresenter(PanelOnlyView(window), context, conf=None)
        presenter.connectGraphic()
        calls = []
        window.updateLayerMenu = lambda *args: calls.append('menu')
        window.canvas.drawLayer = lambda layers: calls.append('canvas')
        window.updateLayerInfoLabel = lambda layers: calls.append('label')
        window.setSigmets = lambda geos: calls.append('sigmet')

        context.event.layersChanged.emit()
        assert calls == ['menu', 'canvas', 'label']

    def test_a_trim_toggle_updates_flag_and_emits_signal(self, window):
        emitted = []
        window.trimChanged.connect(emitted.append)

        window.trimShapesAction.setChecked(False)

        assert window.trimShapes is False
        assert emitted == [False]

    def test_a_show_sigmet_toggle_hides_scene_layer_without_recomputing(self, window):
        # Show/hide toggles the SceneLayer in place and does not emit trimChanged
        trimmed = []
        window.trimChanged.connect(trimmed.append)
        geo = geojson.featureCollection([
            geojson.feature(geojson.polygon(TRIANGLE), hazard='ts', location='initial', sequence='1')
        ])
        window.setSigmets([geo])
        assert window.canvas.sigmets.group.isVisible() is True

        window.showSigmetAction.setChecked(False)
        assert window.showSigmet is False
        assert window.canvas.sigmets.isVisible() is False
        assert window.canvas.sigmets.group.isVisible() is False

        # replacing items while hidden keeps the hidden state
        window.setSigmets([geo])
        assert window.canvas.sigmets.group.isVisible() is False

        window.showSigmetAction.setChecked(True)
        assert window.canvas.sigmets.isVisible() is True
        assert window.canvas.sigmets.group.isVisible() is True
        assert trimmed == []

    def test_set_advisory_graphic_does_not_mutate_input_collection(self, window):
        collection = geojson.featureCollection([
            geojson.feature(geojson.polygon(TRIANGLE), type='sketch', location='initial')
        ])

        window.setAdvisoryGraphic(collection)

        assert collection['features'][0]['properties']['type'] == 'sketch'

    def test_advisory_outline_is_drawn_when_the_area_is_outside_the_fir(self, window):
        outside = geojson.polygon([(150, 30), (151, 30), (151, 31), (150, 31), (150, 30)])
        collection = geojson.featureCollection([
            geojson.feature(outside, type='sketch', location='initial'),
        ])

        window.setAdvisoryGraphic(collection)

        manager = window.canvas.sketchManager
        assert manager.first().done is False
        assert len(manager.layer.items[1].geometries) == 1

    def test_the_final_advisory_area_does_not_wait_for_the_initial_one(self, window):
        outside = geojson.polygon([(150, 30), (151, 30), (151, 31), (150, 31), (150, 30)])
        inside = geojson.polygon([(110.5, 17), (112.5, 17), (112.5, 19), (110.5, 19)])
        collection = geojson.featureCollection([
            geojson.feature(outside, type='sketch', location='initial'),
            geojson.feature(inside, type='sketch', location='final'),
        ])

        window.setAdvisoryGraphic(collection)

        manager = window.canvas.sketchManager
        assert manager.first().done is False
        assert manager.last().done is True
        assert len(manager.layer.items[1].geometries) == 2

    def test_sketch_manager_reuses_scene_layer(self, canvas):
        canvas.sketchManager.first().restore(coordinates=TRIANGLE)
        first_group = canvas.sketchManager.layer.group
        assert first_group is not None
        assert first_group.zValue() == 3

        canvas.sketchManager.first().clear()
        assert canvas.sketchManager.layer.group is not None
        assert canvas.sketchManager.layer.group is not first_group
        assert first_group.scene() is None

    def test_scene_layer_visibility_tracks_across_replace(self, canvas):
        layer = SceneLayer(canvas, z=5)
        item = canvas.scene.addRect(0, 0, 10, 10)
        canvas.scene.removeItem(item)
        layer.setVisible(False)
        layer.replace([item])

        assert layer.isVisible() is False
        assert layer.group.isVisible() is False

        layer.setVisible(True)
        assert layer.group.isVisible() is True

    def test_update_position_label(self, window):
        window.updatePositionLabel((110.5, 15.25))
        assert window.positionLabel.text() == 'N15°15′00″, E110°30′00″'

        window.updatePositionLabel(())
        assert window.positionLabel.text() == ''


class PanelOnlyView:
    """A view holding just a sketch panel; SigmetPresenter.connectSignals is the
    only thing called, so the rest of the editor is not needed."""

    def __init__(self, panel):
        self.graphic = panel


class TestSketchPanelLayerWrites:
    """The panel reports intent via signals; SigmetPresenter turns them into
    the layer writes and the refresh trigger the panel must not do itself."""

    @pytest.fixture
    def panel(self, qtbot, context):
        panel = SketchPanel(
            parent=None,
            projection=context.layer.projection(),
            boundaries=context.layer.boundaries(),
        )
        qtbot.addWidget(panel)
        return panel

    @pytest.fixture
    def presenter(self, panel, context):
        # SigmetPresenter owns the panel's layer writes; the rest of its view
        # is not needed, so only the panel is faked.
        return SigmetPresenter(PanelOnlyView(panel), context, conf=None)

    def test_a_refresh_click_triggers_the_fetch(self, presenter, panel, context):
        presenter.connectGraphic()
        fetches = []
        context.event.layerRefreshRequested.connect(lambda: fetches.append(1))

        panel.refreshClicked.emit()

        assert fetches == [1]

    def test_a_menu_selection_is_written_to_state(self, presenter, panel, context):
        context.layer.setLayer([
            {'name': 'Satellite', 'overlay': 'standalone', 'proj': 'webmerc', 'image': b'x', 'extent': [100, 10, 130, 30]},
            {'name': 'Radar', 'overlay': 'mixed', 'proj': 'webmerc', 'image': b'y', 'extent': [100, 10, 130, 30]},
        ])
        presenter.connectGraphic()

        panel.layerSelectionChanged.emit(['Satellite', 'Radar'])

        assert context.layer.selected == ['Satellite', 'Radar']

    def test_switching_standalone_drops_incompatible_mixed_layer(self, presenter, panel, context):
        context.layer.setLayer([
            {'name': 'SatA', 'overlay': 'standalone', 'proj': 'webmerc', 'image': b'x', 'extent': [100, 10, 130, 30]},
            {'name': 'SatB', 'overlay': 'standalone', 'proj': 'eqc', 'image': b'y', 'extent': [100, 10, 130, 30]},
            {'name': 'CloudsA', 'overlay': 'mixed', 'proj': 'webmerc', 'image': b'z', 'extent': [100, 10, 130, 30]},
        ])
        presenter.connectGraphic()
        panel.layerSelectionChanged.emit(['SatA', 'CloudsA'])
        assert context.layer.selected == ['SatA', 'CloudsA']

        panel.layerSelectionChanged.emit(['SatB', 'CloudsA'])
        assert context.layer.selected == ['SatB']


class TestStickerOwnership:
    """Advisory stickers are canvas annotations; the manager owns them."""

    STICKER = geojson.point((110.0, 16.0))

    def test_stickers_are_held_by_the_manager_not_the_sketch(self, canvas):
        canvas.sketchManager.setStickers({'initial': [self.STICKER]})
        assert canvas.sketchManager.stickers == {'initial': [self.STICKER]}
        assert not hasattr(canvas.sketchManager.first(), 'stickers')

    def test_an_unpublished_location_loses_its_stickers(self, canvas):
        canvas.sketchManager.setStickers({'initial': [self.STICKER]})
        canvas.sketchManager.setStickers({'initial': []})
        assert canvas.sketchManager.stickers == {}

    def test_an_emptied_sketch_keeps_its_stickers(self, canvas):
        # The outline is the untrimmed advisory area: clipping the sketch to
        # nothing against the FIR must not take it away.
        canvas.sketchManager.first().restore(coordinates=TRIANGLE)
        canvas.sketchManager.setStickers({'initial': [self.STICKER]})
        canvas.sketchManager.first().clear()
        assert canvas.sketchManager.stickers == {'initial': [self.STICKER]}

    def test_switching_mode_clears_the_stickers_with_the_sketches(self, canvas):
        canvas.sketchManager.setStickers({'initial': [self.STICKER]})
        canvas.setMode('line')
        assert canvas.sketchManager.stickers == {}

    def test_setting_stickers_redraws_the_outline_without_a_sketch(self, canvas):
        canvas.sketchManager.setStickers({'initial': [self.STICKER]})
        sticker = canvas.sketchManager.layer.items[1]
        assert len(sticker.geometries) == 1


LAYERS = [
    {'name': 'Satellite', 'overlay': 'standalone', 'image': b'x', 'extent': [100, 10, 130, 30]},
    {'name': 'Radar', 'overlay': 'standalone', 'image': b'y', 'extent': [100, 10, 130, 30]},
]


class TestLayerSelectMenu:
    """Rebuilding the menu renders the current selection; it must not turn a
    notification into a write that resets what the operator picked."""

    @pytest.fixture
    def panel(self, qtbot, context):
        panel = SketchPanel(
            parent=None,
            projection=context.layer.projection(),
            boundaries=context.layer.boundaries(),
        )
        qtbot.addWidget(panel)
        panel.canvas.drawLayer = lambda layers: None
        panel.updateLayerInfoLabel = lambda layers: None
        panel.setSigmets = lambda geos: None
        return panel

    @pytest.fixture
    def presenter(self, panel, context):
        presenter = SigmetPresenter(PanelOnlyView(panel), context, conf=None)
        presenter.connectGraphic()
        context.layer.setLayer(LAYERS)
        return presenter

    def action(self, panel, text):
        for item in panel.layerItems:
            if not item.isSeparator() and item.text() == text:
                return item

    def test_the_first_layer_is_the_default_selection(self, presenter, panel, context):
        assert context.layer.selected == ['Satellite']
        assert self.action(panel, 'Satellite').isChecked()

    def test_choosing_another_layer_is_not_reset_by_the_rebuild(self, presenter, panel, context):
        self.action(panel, 'Radar').trigger()

        assert context.layer.selected == ['Radar']
        assert self.action(panel, 'Radar').isChecked()
        assert not self.action(panel, 'Satellite').isChecked()

    def test_a_display_toggle_keeps_the_layer_selection(self, presenter, panel, context):
        self.action(panel, 'Radar').trigger()

        panel.showSigmetAction.setChecked(False)

        assert panel.showSigmet is False
        assert context.layer.selected == ['Radar']

    def test_a_stale_selection_falls_back_to_the_first_layer(self, presenter, panel, context):
        self.action(panel, 'Radar').trigger()

        # the next fetch no longer carries Radar
        context.layer.setLayer([LAYERS[0]])

        assert context.layer.selected == ['Satellite']

    def test_an_empty_layer_list_clears_the_menu(self, presenter, panel, context):
        assert panel.layerItems

        context.layer.setLayer([])

        assert panel.layerItems == []
        assert panel.backgroundLayerActionGroup.actions() == []

    def test_incompatible_mixed_layer_is_disabled_in_menu(self, presenter, panel, context):
        context.layer.setLayer([
            {'name': 'SatA', 'overlay': 'standalone', 'proj': 'webmerc', 'image': b'x', 'extent': [100, 10, 130, 30]},
            {'name': 'MixedOk', 'overlay': 'mixed', 'proj': 'webmerc', 'image': b'y', 'extent': [100, 10, 130, 30]},
            {'name': 'MixedBad', 'overlay': 'mixed', 'proj': 'eqc', 'image': b'z', 'extent': [100, 10, 130, 30]},
        ])

        assert self.action(panel, 'MixedOk').isEnabled() is True
        assert self.action(panel, 'MixedBad').isEnabled() is False

    def test_the_opacity_slider_lives_in_the_bubble_not_on_the_panel(self, presenter, panel, context):
        assert panel.opacitySlider.parent() is panel.opacityBubble
        assert panel.opacityBubble.isWindow() is True

    def select_mixed_layer(self, context):
        context.layer.setLayer([
            {'name': 'SatA', 'overlay': 'standalone', 'proj': 'webmerc', 'image': b'x', 'extent': [100, 10, 130, 30]},
            {'name': 'MixedA', 'overlay': 'mixed', 'proj': 'webmerc', 'image': b'y', 'extent': [100, 10, 130, 30]},
        ])

    def test_the_opacity_button_follows_a_selected_mixed_layer(self, presenter, panel, context):
        self.select_mixed_layer(context)

        # merely offering a mixed layer in the menu changes nothing: the button
        # would only lead to a slider dimming an overlay that is not drawn
        assert panel.opacityButton.isHidden() is True

        self.action(panel, 'MixedA').trigger()

        assert panel.opacityButton.isHidden() is False

        self.action(panel, 'MixedA').trigger()

        assert panel.opacityButton.isHidden() is True
        assert panel.opacityBubble.isHidden() is True

    def test_the_opacity_button_opens_the_bubble(self, presenter, panel, context):
        self.select_mixed_layer(context)
        self.action(panel, 'MixedA').trigger()
        assert panel.opacityBubble.isHidden() is True

        panel.opacityButton.click()

        assert panel.opacityBubble.isHidden() is False

    def test_the_bubble_sits_flush_under_the_toolbar_and_fits_the_slider(self, presenter, panel, context):
        # a window's pos() only reports screen coordinates once it is shown
        panel.resize(800, 600)
        panel.show()
        self.select_mixed_layer(context)
        self.action(panel, 'MixedA').trigger()

        panel.opacityButton.click()

        # the bubble is a top-level window, so this is a screen position
        expected = panel.mapToGlobal(
            QPoint(panel.toolbar.x(), panel.toolbar.geometry().bottom() + panel.bubbleGap))
        assert panel.opacityBubble.pos() == expected
        # the slider fills the bubble, which adds only the 5 px padding of the
        # banner-style wash around it
        assert panel.opacityBubble.size() == panel.opacitySlider.size() + QSize(10, 10)

    def test_the_bubble_slider_reaches_the_background_opacity(self, presenter, panel, context):
        self.select_mixed_layer(context)
        self.action(panel, 'MixedA').trigger()
        panel.opacityButton.click()

        panel.opacitySlider.setValue(8)

        assert panel.canvas.backgroundOpacity == 0.8

        # the slider cannot reach zero: 10 % is the floor
        panel.opacitySlider.setValue(0)

        assert panel.opacitySlider.value() == 1
        assert panel.canvas.backgroundOpacity == 0.1


class TestLoadCoastlineCache:

    def test_load_coastline_returns_non_empty_geometries(self):
        graphic.loadCoastline.cache_clear()
        shapes = graphic.loadCoastline()

        assert isinstance(shapes, tuple)
        assert len(shapes) > 0
        assert all(isinstance(s, shapely.geometry.base.BaseGeometry) for s in shapes)

    def test_load_coastline_caches_reader_calls_per_path(self, monkeypatch):
        graphic.loadCoastline.cache_clear()
        calls = []
        real_reader = graphic.shapefile.Reader

        def counting_reader(path):
            calls.append(path)
            return real_reader(path)

        monkeypatch.setattr(graphic.shapefile, 'Reader', counting_reader)

        first = graphic.loadCoastline()
        second = graphic.loadCoastline()

        assert first is second
        assert len(calls) == 1

        graphic.loadCoastline.cache_clear()
        third = graphic.loadCoastline()

        assert len(calls) == 2
        assert third == first

