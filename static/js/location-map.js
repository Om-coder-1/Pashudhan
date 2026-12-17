"use strict";

(() => {
  if (!window.L) return;
  const message = text => typeof gettext === "function" ? gettext(text) : text;
  const serviceBounds = [[6, 67], [38, 98]];
  const defaultCenter = [22.5, 80.5];

  function buildMap(widget, center, zoom) {
    const map = L.map(widget.querySelector("[data-map-canvas]"), {
      minZoom: 4, maxZoom: 19, maxBounds: serviceBounds, maxBoundsViscosity: 0.9,
      scrollWheelZoom: false,
    }).setView(center, zoom);
    L.tileLayer(widget.dataset.tiles, {
      referrerPolicy: "origin",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    return map;
  }

  function setupMaps(root) {
    for (const widget of root.querySelectorAll("[data-map-preview]")) {
      let map;
      widget.addEventListener("toggle", () => {
        if (!widget.open) return;
        if (map) {
          map.invalidateSize();
          return;
        }
        const point = [Number(widget.dataset.latitude), Number(widget.dataset.longitude)];
        const approximate = widget.hasAttribute("data-map-approximate");
        map = buildMap(widget, point, approximate ? 10 : 16);
        if (approximate) {
          L.circle(point, {radius: 8500, color: "#326345", fillOpacity: 0.15}).addTo(map);
        } else {
          L.marker(point, {title: message("Saved location")}).addTo(map);
        }
      });
    }

    for (const widget of root.querySelectorAll("[data-catalog-map]")) {
      let map;
      widget.addEventListener("toggle", () => {
        if (!widget.open) return;
        if (map) { map.invalidateSize(); return; }
        const rows = JSON.parse(document.getElementById("catalog-map-listings").textContent);
        map = buildMap(widget, defaultCenter, 5);
        const points = rows.map(row => {
          const point = [Number(row.point.lat),Number(row.point.lon)];
          const link = document.createElement("a");
          link.href = row.url;
          link.textContent = row.title;
          L.circle(point,{radius:8500,color:"#326345",fillOpacity:.27}).bindPopup(link).addTo(map);
          return point;
        });
        if (points.length) map.fitBounds(points,{padding:[45,45],maxZoom:10});
      });
    }

    for (const widget of root.querySelectorAll("[data-map-picker]")) {
      const form = widget.closest("form");
      const lat = form.elements.namedItem("map_latitude");
      const lon = form.elements.namedItem("map_longitude");
      const csrf = form.elements.namedItem("csrfmiddlewaretoken");
      const bindings = JSON.parse(widget.dataset.bindings);
      const accuracy = form.elements.namedItem("gps_accuracy");
      const mapAddress = form.elements.namedItem(bindings.address);
      const lookupAddress = mapAddress?.readOnly ? mapAddress : null;
      const status = widget.querySelector("[data-map-status]");
      const query = widget.querySelector("[data-map-query]");
      const results = widget.querySelector("[data-map-results]");
      const manualLat = widget.querySelector("[data-input-latitude]");
      const manualLon = widget.querySelector("[data-input-longitude]");
      let map, marker, pending, pendingSearch;
      const show = text => { status.textContent = message(text); };
      const mark = point => {
        if (marker) marker.setLatLng(point);
        else {
          marker = L.marker(point, {title: message("Selected location"), draggable:true}).addTo(map);
          marker.on("dragend", () => select(marker.getLatLng()));
        }
      };

      function fillAddress(location) {
        for (const [key, name] of Object.entries(bindings)) {
          const field = form.elements.namedItem(name);
          let value = location[key];
          if (!field || value == null) continue;
          if (!value && field.dataset.mapValue !== field.value) continue;
          if ((key === "address" || key === "street") && !location.exact && field.value.trim() &&
              field.dataset.mapValue !== field.value) continue;
          if (field.maxLength > 0) value = value.slice(0, field.maxLength);
          field.value = value;
          field.dataset.mapValue = value;
          field.dispatchEvent(new Event("change", {bubbles:true}));
        }
        form.dispatchEvent(new Event("input", {bubbles:true}));
        show(location.exact ? "Pin saved. Check the address details below." :
          "Pin saved. Area details filled. Add the street or landmark if needed.");
      }

      async function select(point, location = null, gpsAccuracy = null) {
        if (!L.latLngBounds(serviceBounds).contains(point)) {
          show("Choose a location in India.");
          return;
        }
        lat.value = point.lat.toFixed(6);
        lon.value = point.lng.toFixed(6);
        if (lookupAddress) lookupAddress.value = "";
        if (accuracy) accuracy.value = gpsAccuracy !== null && gpsAccuracy <= 100000 ? gpsAccuracy.toFixed(2) : "";
        if (manualLat) { manualLat.value = lat.value; manualLon.value = lon.value; }
        mark(point);
        form.dispatchEvent(new Event("change",{bubbles:true}));
        form.dispatchEvent(new Event("input",{bubbles:true}));
        const saved = form.elements.namedItem("saved_address");
        if (saved) saved.value = "";
        pending?.abort();
        if (location) { pending = null; fillAddress(location); return; }
        const search = new AbortController();
        pending = search;
        show("Finding the address…");
        try {
          const body = new URLSearchParams({latitude: lat.value, longitude: lon.value});
          const response = await fetch(widget.dataset.endpoint, {
            method: "POST", headers: {"X-CSRFToken": csrf.value}, body, signal: search.signal,
          });
          if (pending !== search) return;
          if (response.status === 429) {
            show("The address service is busy. Wait a moment and pin again, or enter the address below.");
            return;
          }
          if (!response.ok) throw new Error("Address lookup unavailable");
          const data = await response.json();
          if (pending !== search) return;
          if (!data.location) {
            show("Pin saved. The map could not find an address here. Enter it below.");
            return;
          }
          fillAddress(data.location);
        } catch (error) {
          if (error.name !== "AbortError" && pending === search) {
            show("Pin saved. The map could not find an address here. Enter it below.");
          }
        }
      }

      function openPicker() {
        if (!widget.open || !widget.getClientRects().length || !widget.querySelector("[data-map-canvas]").clientWidth) return;
        if (map) {
          map.invalidateSize();
          return;
        }
        const savedPoint = [Number(lat.value), Number(lon.value)];
        const remembered = savedPoint.every(Number.isFinite) && L.latLngBounds(serviceBounds).contains(savedPoint);
        const start = remembered ? savedPoint : defaultCenter;
        map = buildMap(widget, start, remembered ? 15 : 5);
        if (remembered) {
          mark(start);
          if (manualLat) { manualLat.value = lat.value; manualLon.value = lon.value; }
        }
        map.on("click", event => select(event.latlng));
      }
      widget.addEventListener("toggle",openPicker);
      if (widget.open) openPicker();
      const refresh = () => {
        if (!widget.open || !widget.getClientRects().length || !widget.querySelector("[data-map-canvas]").clientWidth) return;
        openPicker();
        map?.invalidateSize();
      };
      if (window.ResizeObserver) new ResizeObserver(refresh).observe(widget.querySelector('[data-map-canvas]'));
      form.addEventListener('studio:location', () => {
        if (!map) return;
        const point=[Number(lat.value),Number(lon.value)];
        if(lat.value && lon.value && L.latLngBounds(serviceBounds).contains(point)) {mark(point);map.setView(point,15);}
        else {marker?.remove();marker=null;}
      });
      async function findPlace() {
        const place = query.value.trim();
        if (!place) { show("Enter a town, district, or PIN code."); query.focus(); return; }
        pendingSearch?.abort();
        const search = new AbortController();
        pendingSearch = search;
        results.replaceChildren();
        results.hidden = true;
        show("Finding places…");
        try {
          const response = await fetch(widget.dataset.searchEndpoint, {
            method:"POST", headers:{"X-CSRFToken":csrf.value},
            body:new URLSearchParams({place}), signal:search.signal,
          });
          if (pendingSearch !== search) return;
          if (response.status === 400) { show("Enter a town, district, or PIN code."); return; }
          if (response.status === 429) { show("The address service is busy. Wait a moment and try again."); return; }
          if (!response.ok) throw new Error("Place search unavailable");
          const data = await response.json();
          if (pendingSearch !== search) return;
          for (const row of data.results) {
            const item = document.createElement("li");
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = row.label;
            button.addEventListener("click", () => {
              const point = L.latLng(Number(row.point.lat),Number(row.point.lon));
              map.setView(point,13);
              select(point,row.location);
              results.hidden = true;
            });
            item.append(button);
            results.append(item);
          }
          results.hidden = !data.results.length;
          show(data.results.length ? "Choose a matching place." : "No places found. Try a PIN code or choose a point on the map.");
        } catch (error) {
          if (error.name !== "AbortError" && pendingSearch === search) show("Place search is unavailable. You can still choose a point on the map.");
        }
      }

      widget.querySelector("[data-map-find]").addEventListener("click",findPlace);
      query.addEventListener("keydown",event => {
        if (event.key === "Enter") { event.preventDefault(); findPlace(); }
      });
      const gps = widget.querySelector("[data-map-gps]");
      gps.addEventListener("click", () => {
        if (!window.isSecureContext || !navigator.geolocation) {
          show("Current location requires HTTPS or localhost. You can still choose a point on the map.");
          return;
        }
        gps.disabled = true;
        show("Finding your current location…");
        navigator.geolocation.getCurrentPosition(({coords}) => {
          gps.disabled = false;
          const point = L.latLng(coords.latitude,coords.longitude);
          if (L.latLngBounds(serviceBounds).contains(point)) map.setView(point,16);
          select(point, null, coords.accuracy);
        }, () => {
          gps.disabled = false;
          show("Current location is unavailable. Search or choose a point on the map.");
        }, {enableHighAccuracy:true,timeout:10000,maximumAge:0});
      });

      widget.querySelector("[data-map-center]").addEventListener("click", () => {
        if (map) select(map.getCenter());
      });
      widget.querySelector("[data-map-lookup]").addEventListener("click", () => {
        if (marker) select(marker.getLatLng(), null, accuracy?.value ? Number(accuracy.value) : null);
        else show("Select a pin before filling the address.");
      });
      widget.querySelector("[data-map-coordinates]")?.addEventListener("click", () => {
        const point = [manualLat.valueAsNumber,manualLon.valueAsNumber];
        if (!point.every(Number.isFinite) || !L.latLngBounds(serviceBounds).contains(point)) {
          show("Choose a location in India.");
          return;
        }
        map.setView(point,15);
        select(L.latLng(point[0],point[1]));
      });
      widget.querySelector("[data-map-clear]").addEventListener("click", () => {
        pending?.abort();
        pending = null;
        lat.value = lon.value = "";
        if (lookupAddress) lookupAddress.value = "";
        if (accuracy) accuracy.value = "";
        if (manualLat) { manualLat.value = ""; manualLon.value = ""; }
        marker?.remove();
        marker = null;
        form.dispatchEvent(new Event("input",{bubbles:true}));
        show("Pin cleared. The address fields are still editable.");
      });
    }
  }

  setupMaps(document);
  document.addEventListener("market:updated", event => setupMaps(event.detail));
})();
