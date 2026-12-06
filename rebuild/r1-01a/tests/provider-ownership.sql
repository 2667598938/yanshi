BEGIN;
SET LOCAL search_path=yanshi_a1,pg_catalog;
DO $$ DECLARE a uuid; b uuid; denied boolean := false;
BEGIN
 INSERT INTO auth_providers(provider_key,protocol,namespace,status) VALUES('synthetic-a','test','synthetic','disabled') RETURNING id INTO a;
 INSERT INTO auth_providers(provider_key,protocol,namespace,status) VALUES('synthetic-b','test','synthetic','disabled') RETURNING id INTO b;
 INSERT INTO auth_provider_versions(provider_id,version,config,readiness) VALUES(a,1,'{}','unverified');
 UPDATE auth_providers SET active_version=1 WHERE id=a;
 BEGIN UPDATE auth_providers SET active_version=1 WHERE id=b;
 EXCEPTION WHEN foreign_key_violation THEN denied := true; END;
 ASSERT denied, 'another provider version was accepted';
 RAISE NOTICE 'version ownership pass';
END $$;
ROLLBACK;
