-- BM25 index for source-grounded science retrieval.
CREATE VIRTUAL TABLE learning_materials_fts USING fts5(
  title,
  topic,
  subtopic,
  summary,
  explanation,
  structured_content,
  content='learning_materials',
  content_rowid='rowid',
  tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER learning_materials_fts_insert AFTER INSERT ON learning_materials BEGIN
  INSERT INTO learning_materials_fts(rowid,title,topic,subtopic,summary,explanation,structured_content)
  VALUES(new.rowid,new.title,new.topic,new.subtopic,new.summary,new.explanation,new.structured_content);
END;

CREATE TRIGGER learning_materials_fts_delete AFTER DELETE ON learning_materials BEGIN
  INSERT INTO learning_materials_fts(learning_materials_fts,rowid,title,topic,subtopic,summary,explanation,structured_content)
  VALUES('delete',old.rowid,old.title,old.topic,old.subtopic,old.summary,old.explanation,old.structured_content);
END;

CREATE TRIGGER learning_materials_fts_update AFTER UPDATE ON learning_materials BEGIN
  INSERT INTO learning_materials_fts(learning_materials_fts,rowid,title,topic,subtopic,summary,explanation,structured_content)
  VALUES('delete',old.rowid,old.title,old.topic,old.subtopic,old.summary,old.explanation,old.structured_content);
  INSERT INTO learning_materials_fts(rowid,title,topic,subtopic,summary,explanation,structured_content)
  VALUES(new.rowid,new.title,new.topic,new.subtopic,new.summary,new.explanation,new.structured_content);
END;

INSERT INTO learning_materials_fts(learning_materials_fts) VALUES('rebuild');

