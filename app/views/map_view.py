"""The map of where graduates and open job postings are (ddd.md 4.1.10). OpenStreetMap data as vector
tiles from OpenFreeMap, drawn with MapLibre GL, so the place names on the map follow the chosen
language (Turkish names with TR, English with EN); our data comes from GET /api/map. Texts the script shows are in data-t-* attributes,
so the page translator puts them in the visitor's language."""
from app.i18n import lang, pick
from app.views.layout import button, page_hero, render_page, stat_tiles

ACTIVE = "/map"
MAPLIBRE_CSS = "https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css"
MAPLIBRE_JS = "https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"
MAP_STYLE = "https://tiles.openfreemap.org/styles/dark"  # OpenStreetMap data, free, no key


def render_map_page(data: dict) -> str:
    t = data["totals"]
    tiles = stat_tiles([
        ("Places", t["places"], "", "cities on the map"),
        ("Graduates on the map", t["people"], "/users", "by where they live or work"),
        ("Open postings on the map", t["postings"], "/job-postings", ""),
        ("Remote postings", t["remote_postings"], "/job-postings", "not tied to a city"),
    ], "The map in numbers")
    pending = ""
    if data["pending"]:
        pending = (f'<p class="map-note" data-map-pending>{data["pending"]} places are being located on '
                   'OpenStreetMap; the map fills in on its own.</p>')
    body = f"""
    {page_hero("Map · OpenStreetMap", "Where our <em>graduates</em> are",
               "Our graduates by the city they live or work in, and the open job postings by city. "
               "Graduates: add your city on your profile to appear here.",
               button("Add my city", "/me/profile", "primary", arrow=True) + button("All users", "/users"))}
    {tiles}
    <section class="map-card" data-reveal>
      <div class="map-toolbar">
        <label class="check"><input type="checkbox" data-layer="people" checked /> <span class="map-key key-people"></span> Graduates</label>
        <label class="check"><input type="checkbox" data-layer="postings" checked /> <span class="map-key key-postings"></span> Open job postings</label>
        <span class="map-source">Map data © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors</span>
      </div>
      {pending}
      <div id="map" class="map" role="region" data-style="{MAP_STYLE}" data-lang="{lang()}" aria-label="Map of graduates and job postings"
           data-t-people="{pick("mezun", "graduates")}" data-t-person="{pick("mezun", "graduate")}" data-t-postings="open postings"
           data-t-posting="open posting" data-t-profile="Profile" data-t-empty="Nobody is on the map yet."
           data-t-student="Student" data-t-alumni="Graduate" data-t-class="Class of"
           data-t-n-people="{pick("mezun", "graduates")}" data-t-n-postings="{pick("ilan", "postings")}"
           data-t-n-person="{pick("mezun", "graduate")}" data-t-n-posting="{pick("ilan", "posting")}"></div>
      <noscript><p class="muted">The map needs JavaScript.</p></noscript>
    </section>
    <section class="map-list-wrap" data-reveal>
      <div class="section-head"><h2>By city</h2><span class="label-mono">most first</span></div>
      <div class="map-list" id="map-list"></div>
    </section>
    <link rel="stylesheet" href="{MAPLIBRE_CSS}" crossorigin="" />
    <script src="{MAPLIBRE_JS}" crossorigin=""></script>
    {MAP_SCRIPT}
    """
    return render_page("Map", body, ACTIVE)


MAP_SCRIPT = """
<script>
(function () {
  var el = document.getElementById('map');
  if (!el || !window.maplibregl) return;
  var T = el.dataset, lang = T.lang === 'en' ? 'en' : 'tr';
  // Zooming out stops where the world fills the box (no repeated world, no grey band at the edges).
  function fullWorldZoom() { return Math.max(1, Math.log2(el.clientWidth / 512)); }
  var map = new maplibregl.Map({
    container: el, style: T.style, center: [35, 39], zoom: 3.2, attributionControl: { compact: true },
    scrollZoom: false, renderWorldCopies: false, minZoom: fullWorldZoom()
  });
  window.addEventListener('resize', function () { map.setMinZoom(fullWorldZoom()); });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');
  el.addEventListener('click', function () { map.scrollZoom.enable(); });
  el.addEventListener('mouseleave', function () { map.scrollZoom.disable(); });

  // Every label of the map in the chosen language: the Turkish (or English) name, else the Latin one, else the local one.
  map.on('style.load', function () {
    var name = ['coalesce', ['get', 'name:' + lang], ['get', 'name_' + lang], ['get', 'name:latin'], ['get', 'name']];
    map.getStyle().layers.forEach(function (layer) {
      if (layer.layout && layer.layout['text-field']) {
        try { map.setLayoutProperty(layer.id, 'text-field', name); } catch (e) {}
      }
    });
  });

  var shown = [], fitted = false, tries = 0, last = null;
  var show = { people: true, postings: true };
  function node(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function link(href, text) { var a = node('a', null, text); a.href = href; return a; }

  function section(place, kind) {
    var items = place[kind];
    var wrap = node('div', 'map-pop-part');
    wrap.appendChild(node('div', 'map-pop-sub ' + (kind === 'people' ? 'sub-people' : 'sub-postings'),
      items.length + ' ' + (kind === 'people' ? (items.length === 1 ? T.tPerson : T.tPeople)
                                              : (items.length === 1 ? T.tPosting : T.tPostings))));
    var ul = node('ul');
    items.slice(0, 8).forEach(function (it) {
      var li = node('li');
      if (kind === 'people') {
        li.appendChild(link('/users/' + it.id, it.name));
        var bits = [T.tAlumni + (it.graduation_year ? ' · ' + it.graduation_year : '')];
        if (it.job_title || it.company) bits.push([it.job_title, it.company].filter(Boolean).join(' @ '));
        li.appendChild(node('span', null, bits.join(' · ')));
      } else {
        li.appendChild(link('/job-postings/' + it.id, it.title));
        li.appendChild(node('span', null, it.company));
      }
      ul.appendChild(li);
    });
    if (items.length > 8) ul.appendChild(node('li', 'muted', '+' + (items.length - 8)));
    wrap.appendChild(ul);
    return wrap;
  }

  function popup(place, people, postings) {
    var box = node('div', 'map-pop');
    box.appendChild(node('strong', null, place.name));
    if (people) box.appendChild(section(place, 'people'));
    if (postings) box.appendChild(section(place, 'postings'));
    return box;
  }

  // One marker per city: a green disc with the number of graduates; when the city has open postings,
  // a dashed gold ring hugs it (a city with only postings gets a gold disc with their number).
  function marker(p, people, postings) {
    var n = people || postings;
    var size = Math.round(22 + Math.min(12, Math.sqrt(n) * 3));
    var wrap = node('div', 'mk-wrap');
    wrap.title = p.name;
    var disc = node('span', 'mk' + (people ? ' mk-people' : ' mk-postings-only') + (people && postings ? ' mk-ring' : ''),
                    String(people || postings));
    disc.style.setProperty('--s', size + 'px');
    wrap.appendChild(disc);
    var m = new maplibregl.Marker({ element: wrap })
      .setLngLat([p.lon, p.lat])
      .setPopup(new maplibregl.Popup({ offset: size / 2 + 6, maxWidth: '290px', className: 'map-popup', anchor: 'bottom', focusAfterOpen: false })
        .setDOMContent(popup(p, people > 0, postings > 0))
        // The city moves a little below the middle, so the card above it fits in the map.
        .on('open', function () { map.easeTo({ center: [p.lon, p.lat], offset: [0, el.clientHeight * 0.28], duration: 400 }); }));
    wrap.style.zIndex = String(people + postings);  // the busier city on top of a close neighbour
    return m;
  }

  function draw(data) {
    last = data;
    shown.forEach(function (m) { m.remove(); });
    shown = [];
    var bounds = new maplibregl.LngLatBounds();
    data.places.forEach(function (p) {
      var people = show.people ? p.people.length : 0;
      var postings = show.postings ? p.postings.length : 0;
      if (!people && !postings) return;
      shown.push(marker(p, people, postings).addTo(map));
      bounds.extend([p.lon, p.lat]);
    });
    if (!bounds.isEmpty() && !fitted) { map.fitBounds(bounds, { padding: 64, maxZoom: 6, duration: 0 }); fitted = true; }
    var list = document.getElementById('map-list');
    list.textContent = '';
    if (!data.places.length) list.appendChild(node('p', 'muted', T.tEmpty));
    data.places.forEach(function (p) {
      var b = node('button', 'map-row'); b.type = 'button';
      b.appendChild(node('b', null, p.name));
      var g = p.people.length, j = p.postings.length;
      b.appendChild(node('span', 'mono', g + ' ' + (g === 1 ? T.tNPerson : T.tNPeople) + ' · ' + j + ' ' + (j === 1 ? T.tNPosting : T.tNPostings)));
      b.addEventListener('click', function () { map.flyTo({ center: [p.lon, p.lat], zoom: 9 }); el.scrollIntoView({ behavior: 'smooth', block: 'center' }); });
      list.appendChild(b);
    });
  }

  function load() {
    fetch('/api/map', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (data) {
      draw(data);
      var note = document.querySelector('[data-map-pending]');
      if (data.pending && tries++ < 20) { setTimeout(load, 3000); }
      else if (note) { note.hidden = true; }
    });
  }
  document.querySelectorAll('[data-layer]').forEach(function (box) {
    box.addEventListener('change', function () { show[box.dataset.layer] = box.checked; if (last) draw(last); });
  });
  load();
})();
</script>
"""
