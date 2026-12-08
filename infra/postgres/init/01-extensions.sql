-- DB 볼륨을 처음 만들 때 한 번 실행된다 (docker compose down -v 후 다시 up 하면 재실행).
CREATE EXTENSION IF NOT EXISTS vector;    -- pgvector: 임베딩 저장·유사도 검색
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- 키워드(글자 3-gram) 검색
