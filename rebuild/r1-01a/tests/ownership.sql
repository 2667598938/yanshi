BEGIN;
SET LOCAL search_path=yanshi_a1,pg_catalog;
DO $$
DECLARE p1 uuid; p2 uuid; i1 uuid; d1 uuid; s1 uuid; r1 uuid; f1 uuid := gen_random_uuid(); rejected boolean;
BEGIN
 INSERT INTO principals(kind,status,auth_epoch,permission_epoch) VALUES('user','active',0,0) RETURNING id INTO p1;
 INSERT INTO principals(kind,status,auth_epoch,permission_epoch) VALUES('user','active',0,0) RETURNING id INTO p2;
 INSERT INTO auth_identities(principal_id,provider_key,issuer,app_namespace,subject_digest,status,verified_at,normalization_version) VALUES(p1,'email_password','email','synthetic',decode('01','hex'),'active',now(),'email-v1') RETURNING id INTO i1;
 INSERT INTO auth_credentials(principal_id,identity_id,kind,secret_digest,status,metadata) VALUES(p1,i1,'password',decode('01','hex'),'active','{}');
 rejected := false;
 BEGIN
  INSERT INTO auth_credentials(principal_id,identity_id,kind,secret_digest,status,metadata) VALUES(p1,i1,'password',decode('02','hex'),'active','{}');
 EXCEPTION WHEN unique_violation THEN rejected := true; END;
 ASSERT rejected, 'duplicate active password accepted';
 rejected := false;
 BEGIN
  INSERT INTO auth_credentials(principal_id,identity_id,kind,secret_digest,status,metadata) VALUES(p2,i1,'password',decode('03','hex'),'revoked','{}');
 EXCEPTION WHEN foreign_key_violation THEN rejected := true; END;
 ASSERT rejected, 'cross principal identity accepted';
 INSERT INTO devices(principal_id,device_key,label,platform) VALUES(p1,'synthetic-device','Synthetic','test') RETURNING id INTO d1;
 INSERT INTO auth_sessions(principal_id,device_id,audience,identity_id,auth_epoch,permission_epoch,authenticated_at,expires_at,status,last_activity_at) VALUES(p1,d1,'user',i1,0,0,now(),now()+interval '30 days','active',now()) RETURNING id INTO s1;
 rejected := false;
 BEGIN
  INSERT INTO auth_sessions(principal_id,device_id,audience,auth_epoch,permission_epoch,authenticated_at,expires_at,status,last_activity_at) VALUES(p2,d1,'user',0,0,now(),now()+interval '30 days','active',now());
 EXCEPTION WHEN foreign_key_violation THEN rejected := true; END;
 ASSERT rejected, 'cross principal device accepted';
 INSERT INTO refresh_credentials(principal_id,session_id,family_id,token_digest,issued_at,expires_at,csrf_digest) VALUES(p1,s1,f1,decode('01','hex'),now(),now()+interval '7 days',decode(repeat('01',32),'hex')) RETURNING id INTO r1;
 rejected := false;
 BEGIN
  INSERT INTO refresh_credentials(principal_id,session_id,family_id,token_digest,issued_at,expires_at,csrf_digest) VALUES(p1,s1,gen_random_uuid(),decode('02','hex'),now(),now()+interval '7 days',decode(repeat('02',32),'hex'));
 EXCEPTION WHEN unique_violation THEN rejected := true; END;
 ASSERT rejected, 'second root accepted';
 rejected := false;
 BEGIN
  INSERT INTO refresh_credentials(principal_id,session_id,family_id,parent_id,token_digest,issued_at,expires_at,csrf_digest) VALUES(p1,s1,f1,r1,decode('03','hex'),now(),now()+interval '7 days',decode(repeat('03',32),'hex'));
 EXCEPTION WHEN unique_violation THEN rejected := true; END;
 ASSERT rejected, 'two live refresh accepted';
 UPDATE refresh_credentials SET consumed_at=now() WHERE id=r1;
 INSERT INTO refresh_credentials(principal_id,session_id,family_id,parent_id,token_digest,issued_at,expires_at,csrf_digest) VALUES(p1,s1,f1,r1,decode('04','hex'),now(),now()+interval '7 days',decode(repeat('04',32),'hex'));
 rejected := false;
 BEGIN
  INSERT INTO refresh_credentials(principal_id,session_id,family_id,parent_id,token_digest,issued_at,expires_at,consumed_at,csrf_digest) VALUES(p1,s1,gen_random_uuid(),r1,decode('05','hex'),now(),now()+interval '7 days',now(),decode(repeat('05',32),'hex'));
 EXCEPTION WHEN foreign_key_violation OR unique_violation THEN rejected := true; END;
 ASSERT rejected, 'invalid inheritance accepted';
 RAISE NOTICE 'legal fixture and six ownership/uniqueness rejection assertions passed';
END $$;
ROLLBACK;
