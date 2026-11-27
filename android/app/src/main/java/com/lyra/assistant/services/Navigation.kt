package com.lyra.assistant.services

import android.content.Context
import android.content.Intent
import android.location.Location
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.roundToInt

/**
 * Traffic-aware routes and turn-by-turn driving.
 * - With a Google Maps Platform key: Routes API (live traffic, alternatives, delays).
 * - Without a key: OSRM (free, no live traffic) so she can still give distance and a typical drive time.
 * Turn-by-turn voice guidance is handed to Google Maps or Waze, which do it best.
 */
class Navigation(private val context: Context, private val loc: LocationService) {

    fun resolve(dest: String, home: String, work: String, near: Location?): Place? {
        val q = when (dest.trim().lowercase()) {
            "home", "my house", "house" -> home.ifBlank { return null }
            "work", "office", "the office" -> work.ifBlank { return null }
            else -> dest
        }
        return loc.geocode(q, near)
    }

    fun routeInfo(from: Location, to: Place, mode: String, apiKey: String): String =
        if (apiKey.isNotBlank()) googleRoutes(from, to, mode, apiKey) else osrm(from, to, mode)

    private fun googleRoutes(from: Location, to: Place, mode: String, key: String): String {
        fun wp(lat: Double, lon: Double) = JSONObject().put("location",
            JSONObject().put("latLng", JSONObject().put("latitude", lat).put("longitude", lon)))
        val travel = when (mode) { "walk" -> "WALK"; "bike" -> "BICYCLE"; "transit" -> "TRANSIT"; "two_wheeler" -> "TWO_WHEELER"; else -> "DRIVE" }
        val body = JSONObject()
            .put("origin", wp(from.latitude, from.longitude))
            .put("destination", wp(to.lat, to.lon))
            .put("travelMode", travel)
            .put("computeAlternativeRoutes", true)
            .put("languageCode", "en")
        if (travel == "DRIVE" || travel == "TWO_WHEELER") {
            body.put("routingPreference", "TRAFFIC_AWARE_OPTIMAL")
            body.put("extraComputations", JSONArray().put("TRAFFIC_ON_POLYLINE"))
        }
        val res = Http.postJson(
            "https://routes.googleapis.com/directions/v2:computeRoutes", body,
            mapOf(
                "X-Goog-Api-Key" to key,
                "X-Goog-FieldMask" to "routes.duration,routes.staticDuration,routes.distanceMeters,routes.description," +
                    "routes.warnings,routes.travelAdvisory.speedReadingIntervals,routes.legs.steps.navigationInstruction"
            )
        )
        val routes = res.optJSONArray("routes") ?: return "No route found to ${to.label}."
        val sb = StringBuilder("Destination: ${to.label}\nLive traffic routes (fastest first):\n")
        val parsed = (0 until routes.length()).map { routes.getJSONObject(it) }
            .sortedBy { it.optString("duration").trimEnd('s').toDoubleOrNull() ?: 9e9 }
        parsed.forEachIndexed { i, r ->
            val dur = r.optString("duration").trimEnd('s').toDoubleOrNull() ?: 0.0
            val free = r.optString("staticDuration").trimEnd('s').toDoubleOrNull() ?: dur
            val delay = ((dur - free) / 60).roundToInt()
            val jams = r.optJSONObject("travelAdvisory")?.optJSONArray("speedReadingIntervals")?.let { arr ->
                (0 until arr.length()).count { arr.getJSONObject(it).optString("speed") == "TRAFFIC_JAM" }
            } ?: 0
            sb.append("${i + 1}. via ${r.optString("description", "main route")}: ${(dur / 60).roundToInt()} min, ")
                .append("%.1f km".format(r.optInt("distanceMeters") / 1000.0))
                .append(if (delay > 0) ", $delay min slower than usual due to traffic" else ", traffic is light")
                .append(if (jams > 0) ", $jams heavy-traffic stretches" else "").append("\n")
            if (i == 0) {
                val steps = r.optJSONArray("legs")?.optJSONObject(0)?.optJSONArray("steps")
                if (steps != null) {
                    sb.append("   First steps: ")
                    for (s in 0 until minOf(4, steps.length())) {
                        steps.getJSONObject(s).optJSONObject("navigationInstruction")?.optString("instructions")
                            ?.let { sb.append(it.replace("\n", " ")).append(". ") }
                    }
                    sb.append("\n")
                }
            }
        }
        return sb.toString()
    }

    private fun osrm(from: Location, to: Place, mode: String): String {
        val profile = when (mode) { "walk" -> "foot"; "bike" -> "bike"; else -> "driving" }
        val j = Http.getJson(
            "https://router.project-osrm.org/route/v1/$profile/${from.longitude},${from.latitude};${to.lon},${to.lat}" +
                "?overview=false&alternatives=true&steps=true"
        )
        val routes = j.optJSONArray("routes") ?: return "No route found to ${to.label}."
        val sb = StringBuilder("Destination: ${to.label}\nNote: no live traffic (add a Google Maps key in settings for live traffic). Typical times:\n")
        for (i in 0 until routes.length()) {
            val r = routes.getJSONObject(i)
            val leg = r.getJSONArray("legs").getJSONObject(0)
            sb.append("${i + 1}. via ${leg.optString("summary", "main route")}: ${(r.getDouble("duration") / 60).roundToInt()} min, ")
                .append("%.1f km\n".format(r.getDouble("distance") / 1000))
        }
        return sb.toString()
    }

    /** Opens turn-by-turn navigation with spoken directions. */
    fun startNavigation(to: Place?, query: String, mode: String, app: String): String {
        val dest = to?.let { "${it.lat},${it.lon}" } ?: Uri.encode(query)
        val intent = if (app == "waze") {
            Intent(Intent.ACTION_VIEW, Uri.parse(
                to?.let { "waze://?ll=${it.lat},${it.lon}&navigate=yes" } ?: "waze://?q=${Uri.encode(query)}&navigate=yes"))
        } else {
            val m = when (mode) { "walk" -> "w"; "bike" -> "b"; "two_wheeler" -> "l"; else -> "d" }
            Intent(Intent.ACTION_VIEW, Uri.parse("google.navigation:q=$dest&mode=$m")).setPackage("com.google.android.apps.maps")
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            context.startActivity(intent)
            "Started ${if (app == "waze") "Waze" else "Google Maps"} navigation to ${to?.label ?: query}."
        } catch (e: Exception) {
            val web = Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/maps/dir/?api=1&destination=$dest&travelmode=driving"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(web)
            "Opened directions to ${to?.label ?: query} in the browser (no navigation app found)."
        }
    }

    fun showTraffic(): String {
        val i = Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=traffic")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        i.setPackage("com.google.android.apps.maps")
        return try { context.startActivity(i); "Opened the traffic map." } catch (e: Exception) { "Google Maps isn't installed." }
    }
}
