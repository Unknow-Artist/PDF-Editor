# Migrierte PDF-Engine-Aufrufstellen (1.9.4 → 2.0.0)

Automatisch ermittelt (tools/ nicht ausgeliefert; Methode: AST-Analyse der Quelltexte 1.9.4 und 2.0.0). Aufgeführt ist jede Funktion von 1.9.4, die die PDF-Engine direkt nutzte (Aufrufe von `fz.`/`pymupdf.`, Seiten-/Dokumentmethoden wie `get_pixmap`, `get_text`, `insert_*`, `add_*_annot`, `apply_redactions`, `save`, `tobytes`, `xref_*`, `embfile_*` …), mit der Zahl der Fundstellen und dem neuen Ort. Für die Oberfläche: die Dienst-Operationen (protocol.py), die die Funktion in 2.0.0 – direkt oder über Hilfsfunktionen – aufruft. «ohne Engine» = rechnet nur noch mit der Seitengeometrie vom Dienst (geom.py).

| Datei 1.9.4 | Funktion | Fundstellen | Neu (2.0.0) |
|---|---|--:|---|
| pdf_editor.py | `group_blocks` | 5 | im PDF-Dienst: textblocks.py |
| pdf_editor.py | `Obj.__init__` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `PdfView.rebuild` | 1 | page_info |
| pdf_editor.py | `PdfView.render_page` | 4 | load_state, marks, render |
| pdf_editor.py | `PdfView.to_pdf` | 2 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `PdfView.to_scene` | 2 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `PdfView.pt_to_scene` | 2 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `PdfView.fit_page` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `PdfView.select_obj` | 1 | page_info |
| pdf_editor.py | `PdfView.selected_obj` | 1 | load_state, page_info |
| pdf_editor.py | `PdfView.draw_obj_selection` | 1 | page_info |
| pdf_editor.py | `PdfView.scene_to_view_rect` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `PdfView.mouseMoveEvent` | 1 | chars, marks, page_info |
| pdf_editor.py | `PdfView.mouseReleaseEvent` | 2 | add_ink, add_line, add_marks, add_markup, add_shape, add_widget, annot_move, annot_set_rect, box_create, box_info, box_move, box_replace, chars, comments, field_names, image_create, image_resize, load_state, marks, stamp_add, text_redaction_rects |
| pdf_editor.py | `MainWindow._build_actions` | 2 | comments, image_import, insert_blank, insert_pdf, load_state, open, restack, rotate_pages, select_pages |
| pdf_editor.py | `MainWindow._build_toolbars` | 2 | load_state, search |
| pdf_editor.py | `MainWindow.new_document` | 2 | active_content, apply_redactions, audit, comments, export, load_state, marks, new_document, purge_terms, sanitize, search, toc |
| pdf_editor.py | `MainWindow._load_doc` | 3 | comments, load_state, marks, search, toc |
| pdf_editor.py | `MainWindow._prepared_copy` | 4 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow._write` | 1 | export, verify_saved |
| pdf_editor.py | `MainWindow._regions_now` | 3 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `MainWindow._file_problems` | 1 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow._offer_sanitize` | 1 | active_content, audit, comments, load_state, purge_terms, render, sanitize |
| pdf_editor.py | `MainWindow.save_as` | 1 | active_content, apply_redactions, audit, export, load_state, marks, purge_terms, sanitize |
| pdf_editor.py | `MainWindow.save_compressed` | 3 | active_content, apply_redactions, audit, comments, export, load_state, marks, purge_terms, sanitize, toc, verify_saved |
| pdf_editor.py | `MainWindow.protect_dialog` | 9 | active_content, apply_redactions, audit, comments, export, load_state, marks, purge_terms, sanitize, verify_saved |
| pdf_editor.py | `MainWindow.export_images` | 6 | comments, export_png, load_state |
| pdf_editor.py | `MainWindow.print_dialog` | 1 | load_state, render |
| pdf_editor.py | `MainWindow.render_to_printer` | 3 | load_state, render |
| pdf_editor.py | `MainWindow.maybe_save` | 1 | active_content, apply_redactions, audit, export, load_state, marks, purge_terms, sanitize |
| pdf_editor.py | `MainWindow.dropEvent` | 3 | active_content, apply_redactions, audit, comments, export, insert_pdf, load_state, marks, open, purge_terms, sanitize, search, toc |
| pdf_editor.py | `MainWindow._build_thumbs` | 2 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `MainWindow._render_thumb` | 3 | load_state, render |
| pdf_editor.py | `MainWindow._snap` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `MainWindow._page_changed` | 1 | comments, load_state, marks, page_info, render |
| pdf_editor.py | `MainWindow._modify` | 1 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow._modify_pages` | 1 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow._structure_changed` | 2 | comments, load_state, marks, toc |
| pdf_editor.py | `MainWindow.insert_blank` | 2 | comments, insert_blank, load_state, render, toc |
| pdf_editor.py | `MainWindow._open_source` | 2 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow.insert_pdfs` | 7 | comments, insert_pdf, load_state, marks, open, search, toc |
| pdf_editor.py | `MainWindow.insert_pdf_dialog` | 1 | comments, insert_pdf, load_state, marks, open, search, toc |
| pdf_editor.py | `MainWindow.insert_images_as_pages` | 2 | comments, image_import, insert_images, load_state, render, toc |
| pdf_editor.py | `MainWindow._apply_order` | 1 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow._thumbs_reordered` | 1 | comments, load_state, render, select_pages, toc |
| pdf_editor.py | `MainWindow.move_pages` | 1 | comments, load_state, render, select_pages, toc |
| pdf_editor.py | `MainWindow.rotate_pages` | 2 | comments, load_state, render, rotate_pages, toc |
| pdf_editor.py | `MainWindow.delete_pages` | 1 | comments, load_state, render, select_pages, toc |
| pdf_editor.py | `MainWindow.extract_pages` | 2 | apply_redactions, comments, export, load_state, marks, verify_saved |
| pdf_editor.py | `MainWindow._thumb_context_menu` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `MainWindow.refresh_bookmarks` | 1 | load_state, toc |
| pdf_editor.py | `MainWindow._bookmark_clicked` | 1 | load_state, toc |
| pdf_editor.py | `MainWindow._toc_op` | 1 | comments, load_state, render, set_toc, toc |
| pdf_editor.py | `MainWindow.add_bookmark` | 3 | comments, load_state, page_info, set_toc, toc |
| pdf_editor.py | `MainWindow.rename_bookmark` | 1 | comments, load_state, set_toc, toc |
| pdf_editor.py | `MainWindow.delete_bookmark` | 1 | comments, load_state, set_toc, toc |
| pdf_editor.py | `MainWindow.refresh_comments` | 9 | comments, load_state |
| pdf_editor.py | `MainWindow._comment_clicked` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `MainWindow.words` | 2 | load_state, page_info |
| pdf_editor.py | `MainWindow.chars` | 1 | chars, comments, load_state |
| pdf_editor.py | `MainWindow.select_char_lines` | 1 | chars, load_state |
| pdf_editor.py | `MainWindow.blocks` | 5 | load_state, page_info |
| pdf_editor.py | `MainWindow.objects` | 3 | load_state, page_info |
| pdf_editor.py | `MainWindow.delete_object` | 1 | comments, erase, load_state, render, toc |
| pdf_editor.py | `MainWindow.move_object` | 4 | annot_move, box_move, comments, page_info, render, toc |
| pdf_editor.py | `MainWindow.resize_object` | 1 | annot_set_rect, box_info, box_replace, comments, image_resize, load_state, page_info, render |
| pdf_editor.py | `MainWindow.scale_object` | 3 | annot_set_rect, box_info, box_replace, comments, image_resize, load_state, page_info |
| pdf_editor.py | `MainWindow.select_words` | 3 | load_state, page_info |
| pdf_editor.py | `MainWindow.select_lines` | 1 | page_info |
| pdf_editor.py | `MainWindow.erasable_at` | 6 | load_state, page_info |
| pdf_editor.py | `MainWindow.annot_at` | 3 | load_state, page_info |
| pdf_editor.py | `MainWindow.tooltip_at` | 5 | load_state, marks, page_info |
| pdf_editor.py | `MainWindow.click_in_view` | 4 | comments, edit_annot, fill_widget, load_state, page_info |
| pdf_editor.py | `MainWindow.fill_widget` | 9 | comments, fill_widget, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow.edit_note` | 12 | comments, edit_annot, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow._style_annot` | 1 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow.edit_text_at` | 14 | comments, edit_block, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow.add_text_at` | 1 | box_create, comments, load_state |
| pdf_editor.py | `MainWindow.add_textbox` | 3 | box_create, comments, load_state |
| pdf_editor.py | `MainWindow.add_formula_at` | 1 | box_create, comments, load_state |
| pdf_editor.py | `MainWindow.resize_box` | 2 | box_info, box_replace, comments, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow.add_mark` | 3 | add_markup, comments, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow.add_note_at` | 1 | add_note, comments, load_state, render, toc |
| pdf_editor.py | `MainWindow.add_ink` | 2 | add_ink, comments, load_state, render, toc |
| pdf_editor.py | `MainWindow.add_line` | 3 | add_line, comments, load_state, render, toc |
| pdf_editor.py | `MainWindow.finish_rect` | 5 | add_marks, add_shape, add_widget, box_create, comments, field_names, image_create, load_state, marks, page_info, render, stamp_add, toc |
| pdf_editor.py | `MainWindow.place_image` | 1 | comments, image_create, page_info, render, stamp_add, toc |
| pdf_editor.py | `MainWindow.paste_clipboard` | 4 | comments, image_create, image_from_raw, image_import, load_state, page_info, stamp_add |
| pdf_editor.py | `MainWindow._scan_marks` | 3 | entfällt in der Oberfläche |
| pdf_editor.py | `MainWindow.mark_count` | 2 | comments, load_state, marks |
| pdf_editor.py | `MainWindow.text_redaction_rects` | 1 | chars, comments, load_state, marks, text_redaction_rects, toc |
| pdf_editor.py | `MainWindow.remove_mark_at` | 2 | comments, load_state, marks, remove_mark_at, render |
| pdf_editor.py | `MainWindow.apply_redaction_marks` | 4 | apply_redactions, comments, load_state, marks, render, toc |
| pdf_editor.py | `MainWindow.redact_rect` | 2 | comments, load_state, redact_rect, render, toc |
| pdf_editor.py | `MainWindow.redact_all_hits` | 1 | add_marks_multi, apply_redactions, comments, load_state, marks, render, search |
| pdf_editor.py | `MainWindow._unique_field_name` | 1 | comments, field_names, load_state |
| pdf_editor.py | `MainWindow.add_form_field` | 8 | add_widget, comments, field_names, load_state, render, toc |
| pdf_editor.py | `MainWindow.erase_at` | 2 | comments, erase, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow.clear_page_marks` | 7 | clear_markups, comments, load_state, page_info, render, toc |
| pdf_editor.py | `MainWindow.add_watermark` | 2 | comments, load_state, render, toc, watermark |
| pdf_editor.py | `MainWindow.add_page_numbers` | 2 | comments, load_state, page_numbers, render, toc |
| pdf_editor.py | `MainWindow.context_menu` | 9 | add_note, annot_set_rect, box_create, box_info, box_replace, comments, edit_annot, edit_block, erase, image_resize, load_state, marks, page_info, remove_mark_at, restack |
| pdf_editor.py | `MainWindow.run_search` | 1 | comments, load_state, search |
| pdf_editor.py | `MainWindow.mark_all_hits` | 1 | add_markup, comments, load_state, render, search, toc |
| pdf_editor.py | `MainWindow.about` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| pdf_editor.py | `main` | 2 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| dialogs.py | `png_bytes` | 1 | ohne Engine (nur Geometrie/Daten vom Dienst) |
| dialogs.py | `formula_png` | 5 | entfällt in der Oberfläche |
| security.py | `disable_javascript` | 3 | im PDF-Dienst: engine.py |
| security.py | `open_pdf_bytes` | 1 | im PDF-Dienst: engine.py |
| security.py | `check_limits` | 3 | im PDF-Dienst: engine.py |
| security.py | `check_embedded` | 2 | im PDF-Dienst: engine.py |
| security.py | `decrypted_copy` | 3 | im PDF-Dienst: engine.py |
| security.py | `reopen` | 1 | im PDF-Dienst: engine.py |
| security.py | `atomic_save` | 6 | entfernt (ersetzt durch Dienst-Operationen, siehe service.py) |
| security.py | `redaction_marks` | 3 | im PDF-Dienst: engine.py |
| security.py | `add_mark` | 2 | im PDF-Dienst: engine.py; die Oberfläche ruft dafür den Dienst auf |
| security.py | `suspend_marks` | 2 | im PDF-Dienst: engine.py |
| security.py | `_touches` | 1 | im PDF-Dienst: engine.py |
| security.py | `_complex_paths` | 1 | im PDF-Dienst: engine.py |
| security.py | `_redraw_simple` | 3 | im PDF-Dienst: engine.py |
| security.py | `_page_xobjects` | 6 | im PDF-Dienst: engine.py |
| security.py | `_stream_xrefs` | 2 | im PDF-Dienst: engine.py |
| security.py | `alt_texts_in_page` | 1 | im PDF-Dienst: engine.py |
| security.py | `_struct_elems` | 8 | im PDF-Dienst: engine.py |
| security.py | `strip_hidden_alternatives` | 6 | im PDF-Dienst: engine.py |
| security.py | `redact_rects` | 24 | im PDF-Dienst: engine.py |
| security.py | `page_chars` | 5 | im PDF-Dienst: engine.py |
| security.py | `_dry_run_removed` | 9 | im PDF-Dienst: engine.py |
| security.py | `text_redaction_rects` | 3 | im PDF-Dienst: engine.py; die Oberfläche ruft dafür den Dienst auf |
| security.py | `_words_inside` | 4 | im PDF-Dienst: engine.py |
| security.py | `_chars_inside` | 6 | im PDF-Dienst: engine.py |
| security.py | `region_words` | 7 | im PDF-Dienst: engine.py |
| security.py | `verify_redaction` | 8 | im PDF-Dienst: engine.py |
| security.py | `file_structure_problems` | 4 | im PDF-Dienst: engine.py |
| security.py | `_bounded_stream` | 3 | im PDF-Dienst: engine.py |
| security.py | `pdf_residues` | 5 | im PDF-Dienst: engine.py |
| security.py | `searchable_extras` | 2 | im PDF-Dienst: engine.py |
| security.py | `hidden_occurrences` | 6 | im PDF-Dienst: engine.py |
| security.py | `redaction_audit` | 2 | im PDF-Dienst: engine.py |
| security.py | `_purge_other_objects` | 9 | im PDF-Dienst: engine.py |
| security.py | `purge_term` | 17 | im PDF-Dienst: engine.py |
| security.py | `words_in_rect` | 2 | im PDF-Dienst: engine.py |
| security.py | `active_content` | 10 | im PDF-Dienst: engine.py |
| security.py | `remove_active_content` | 18 | im PDF-Dienst: engine.py |
| security.py | `drop_null_keys` | 10 | im PDF-Dienst: engine.py |
| security.py | `sanitize` | 10 | im PDF-Dienst: engine.py |
| security.py | `_probe_open` | 8 | entfernt (ersetzt durch Dienst-Operationen, siehe service.py) |
| security.py | `_probe_inspect` | 15 | entfernt (ersetzt durch Dienst-Operationen, siehe service.py) |
| security.py | `_pdf_texts` | 5 | im PDF-Dienst: engine.py |
| security.py | `_attachment_items` | 5 | im PDF-Dienst: engine.py |
| security.py | `_probe_attachments` | 4 | entfernt (ersetzt durch Dienst-Operationen, siehe service.py) |
| security.py | `_probe_optimize` | 4 | entfernt (ersetzt durch Dienst-Operationen, siehe service.py) |
| security.py | `has_attachments` | 3 | im PDF-Dienst: engine.py |
| security.py | `attachment_texts` | 1 | im PDF-Dienst: engine.py |
| boxes.py | `_load` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_resources_target` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_add_xobject` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_drop_resource` | 5 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_append_content` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_prepend_content` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `create` | 11 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_finish` | 4 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `create_image` | 11 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `image_xref` | 5 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `annot_to_image` | 4 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_matrix` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `list_boxes` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_cut` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_insert_near` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_replace_invocation` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `restack` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `move` | 9 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `_rename_invocation` | 1 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `remove` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `strip_data` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `all_data_xrefs` | 2 | boxes.py (nur im PDF-Dienst) |
| boxes.py | `data_text` | 1 | boxes.py (nur im PDF-Dienst) |
| textengine.py | `load_font` | 2 | textengine.py (nur im PDF-Dienst) |
| textengine.py | `write_block` | 5 | textengine.py (nur im PDF-Dienst) |
| textengine.py | `view_rect_to_page` | 1 | textengine.py (nur im PDF-Dienst) |
| textengine.py | `page_rect_to_view` | 1 | textengine.py (nur im PDF-Dienst) |
| textengine.py | `render_items` | 5 | textengine.py (nur im PDF-Dienst) |

**Summe:** 183 Funktionen mit 634 Engine-Fundstellen in 1.9.4. In 2.0.0 enthält kein Oberflächen-Modul mehr einen Engine-Import (tests/architecture_test.py, Abschnitt A; Laufzeitnachweis Abschnitt B).
