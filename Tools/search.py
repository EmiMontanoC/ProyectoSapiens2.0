import Levenshtein as lev
from rank_bm25 import BM25Okapi
from Tools import db,textutils

def search(query, top_n=10):
    """Busca en el indice invertido y devuelve los top_n resultados mas relevantes."""
    frag_keys = fuzz_search(query)
    if not frag_keys:
        return []
    frag_candidates = []
    for key in frag_keys:
        frag_candidates.extend(db.rindex_match_f(key))
    # frag_candidates es una lista de (f_id)
    # Agrupamos por f_id
    frag_candidates = set(frag_candidates)
    corpus = []
    position_map=[]
    for pos,text in db.get_all_fragments():
        corpus.append(text.split())
        position_map.append(pos)
    bm25 = BM25Okapi(corpus)
    id_to_pos = {f_id: position for position, f_id in enumerate(position_map)}
    candidate_positions =[id_to_pos[f_id] for f_id in frag_candidates if f_id in id_to_pos]
    scores = bm25.get_batch_scores(list(frag_keys),candidate_positions)
    matched_frags = list(zip([position_map[pos] for pos in candidate_positions],scores))
    matched_frags.sort(key=lambda x: x[1], reverse=True)
    normalized = score_normalizing(matched_frags[:100])
    query = textutils.normalize(query)
    query_words = query.split()
    scored = final_scoreing(normalized, query_words, len(normalized))
    return group_by_document(scored, top_n)
    
    
def group_by_document(scored, top_n):
    """Agrupa los fragmentos puntuados por documento."""
    score_of = dict(scored)  # f_id -> final_score
    docs = {}
    for r in db.get_fragments_by_ids(score_of.keys()):
        doc = docs.setdefault(r["doc_id"], {
            "doc_name": r["link_text"],
            "doc_url": r["url"],
            "fragments": [],
            "overall_score": 0,
        })
        doc["fragments"].append({
            "text": r["segment_og"],
            "score": score_of[r["f_id"]],
            "page_num": r["page_num"],
        })
    results = list(docs.values())
    for doc in results:
        doc["fragments"].sort(key=lambda f: f["score"], reverse=True)
        doc["overall_score"] = doc["fragments"][0]["score"]  # el mejor fragmento
    results.sort(key=lambda d: d["overall_score"], reverse=True)
    return results[:top_n]

    
    
def fuzz_search(query, threshold=0.70):
    """Busca en el indice invertido usando coincidencia difusa y devuelve resultados con similitud >= threshold."""
    query = textutils.normalize(query)
    words = query.split()
    if not words:
        return []
    vocab = db.rindex_vocab()
    matches = []
    for word in words:
        for v in vocab:
            if lev.ratio(word, v) >= threshold:
                matches.append(v)
    return set(matches)

def score_normalizing(candidates):
    if not candidates:
        return []
    best = max(score for f_id,score in candidates)
    if best <= 0:
        return candidates
    normalized = [(f_id,score/best) for f_id,score in candidates]
    return normalized





def frag_query_ranking(query_words,fragment):
    best_scores=[]
    if not query_words:
        return 0
    for query_word in query_words:
        best = 0
        for frag_word in fragment:
            if abs(len(query_word)-len(frag_word)) > 2:
                continue
            
            similarity = lev.ratio(query_word,frag_word)
            
            best = max(best,similarity)
            
        best_scores.append(best)
        
    return sum(best_scores)/len(best_scores)


def mix_score(similarity,bm_score,lev_weight=0.65,bm_weight=0.35):
    return (bm_weight*bm_score)+(lev_weight*similarity)

def final_scoreing(top_candidates,query_words,top_n):
    final_candidates=[]
    for f_id , bm_score in top_candidates:
        fragment_words = db.get_fragment(f_id).split()
        final_score=mix_score(frag_query_ranking(query_words,fragment_words),bm_score)
        final_candidates.append((f_id,final_score))
    final_candidates.sort(key=lambda x:x[1],reverse=True)
    return final_candidates[:top_n]
        
        
        
