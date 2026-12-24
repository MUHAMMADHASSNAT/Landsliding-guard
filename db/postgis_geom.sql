-- Applied by the API at startup when the database is PostgreSQL (idempotent).
-- The app stores geometry as GeoJSON text so the same code runs on SQLite; here we add
-- real PostGIS geometry columns, kept in sync by triggers, with GIST indexes, so spatial
-- SQL (ST_DWithin, ST_Intersects, ...) works for analysis and future API queries.
CREATE EXTENSION IF NOT EXISTS postgis;

ALTER TABLE sites         ADD COLUMN IF NOT EXISTS geom geometry(Geometry, 4326);
ALTER TABLE road_segments ADD COLUMN IF NOT EXISTS geom geometry(LineString, 4326);
ALTER TABLE reports       ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);

CREATE OR REPLACE FUNCTION lsg_geom_from_text() RETURNS trigger AS $$
BEGIN
  IF NEW.geometry IS NOT NULL AND NEW.geometry <> '' THEN
    NEW.geom := ST_SetSRID(ST_GeomFromGeoJSON(NEW.geometry), 4326);
  ELSE
    NEW.geom := ST_SetSRID(ST_MakePoint(NEW.lon, NEW.lat), 4326);
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION lsg_geom_from_line() RETURNS trigger AS $$
BEGIN
  NEW.geom := ST_SetSRID(ST_GeomFromGeoJSON(NEW.geometry), 4326);
  RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION lsg_geom_from_latlon() RETURNS trigger AS $$
BEGIN
  NEW.geom := ST_SetSRID(ST_MakePoint(NEW.lon, NEW.lat), 4326);
  RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS sites_geom ON sites;
CREATE TRIGGER sites_geom BEFORE INSERT OR UPDATE OF geometry, lat, lon ON sites
  FOR EACH ROW EXECUTE FUNCTION lsg_geom_from_text();
DROP TRIGGER IF EXISTS road_segments_geom ON road_segments;
CREATE TRIGGER road_segments_geom BEFORE INSERT OR UPDATE OF geometry ON road_segments
  FOR EACH ROW EXECUTE FUNCTION lsg_geom_from_line();
DROP TRIGGER IF EXISTS reports_geom ON reports;
CREATE TRIGGER reports_geom BEFORE INSERT OR UPDATE OF lat, lon ON reports
  FOR EACH ROW EXECUTE FUNCTION lsg_geom_from_latlon();

-- back-fill rows inserted before the triggers existed
UPDATE sites SET geom = CASE WHEN geometry IS NOT NULL AND geometry <> ''
  THEN ST_SetSRID(ST_GeomFromGeoJSON(geometry), 4326) ELSE ST_SetSRID(ST_MakePoint(lon, lat), 4326) END
  WHERE geom IS NULL;
UPDATE road_segments SET geom = ST_SetSRID(ST_GeomFromGeoJSON(geometry), 4326) WHERE geom IS NULL;
UPDATE reports SET geom = ST_SetSRID(ST_MakePoint(lon, lat), 4326) WHERE geom IS NULL;

CREATE INDEX IF NOT EXISTS sites_geom_gix         ON sites USING GIST (geom);
CREATE INDEX IF NOT EXISTS road_segments_geom_gix ON road_segments USING GIST (geom);
CREATE INDEX IF NOT EXISTS reports_geom_gix       ON reports USING GIST (geom);
