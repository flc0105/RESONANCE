"""Business validation and transaction ownership."""
from backend.collections.listening import repository as repo
from backend.collections.listening.contract import MINIMUM_HISTORY_SECONDS, PLAY_COUNT_SECONDS, SHORT_TRACK_COMPLETION_RATIO
import math
import uuid
import time
from datetime import datetime, timezone

def play_threshold(duration):
    return duration * SHORT_TRACK_COMPLETION_RATIO if 0 < duration <= PLAY_COUNT_SECONDS else PLAY_COUNT_SECONDS


class ListeningService:
    def __init__(self,database):
        self.database = database

    def record(self, track_id, session_id, segments):
        try:
            key=str(uuid.UUID(session_id))
        except (TypeError, ValueError, AttributeError): raise ValueError('Invalid playback session') from None
        if not isinstance(track_id,str): raise ValueError('Invalid track ID')
        if not isinstance(segments,list) or not 1 <= len(segments) <= 256: raise ValueError('Invalid listening segments')
        validated=[]
        for segment in segments:
            try:
                sid=str(uuid.UUID(segment['id']))
                start,end,seconds=(segment[k] for k in ('start','end','seconds'))
            except (KeyError, TypeError, ValueError, AttributeError): raise ValueError('Invalid listening segment') from None
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (start,end,seconds)):
                raise ValueError('Invalid listening segment')
            if not 0 < start < end <= time.time()+300 or not 0 < seconds <= (end-start)*16+.5 or end-start>86400:
                raise ValueError('Invalid listening interval')
            validated.append((key,sid,start,end,seconds))
        # Deduplicate before testing eligibility; retrying a segment cannot qualify it twice.
        unique={}
        for row in validated:
            if row[1] in unique and unique[row[1]] != row:
                raise ValueError('Conflicting listening segment')
            unique[row[1]]=row
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            track=repo.track(c,track_id)
            if not track: raise KeyError('Track not found')
            old=repo.session(c,key)
            if old and old['track_id']!=track_id: raise ValueError('Playback session belongs to another track')
            # A new session must arrive with its initial qualifying batch. Once
            # accepted, later small batches (including pause/exit) remain valid.
            if not old and sum(row[4] for row in unique.values()) < MINIMUM_HISTORY_SECONDS:
                return {'id':track_id,'count':repo.count(c,track_id)}
            repo.insert_session(c,key,track_id)
            for row in validated:
                previous=repo.segment(c,row)
                if previous and tuple(previous)!=row[2:]: raise ValueError('Conflicting listening segment')
                repo.insert_segment(c,row)
            # Derive the first threshold crossing from actual intervals, even when
            # delivery is delayed or out of order. A session can count only once.
            total=0.0; counted_at=None; last=0.0
            threshold=max(MINIMUM_HISTORY_SECONDS,play_threshold(track['duration'] or 0))
            for row in repo.segments(c,key):
                start,end,seconds=row
                if counted_at is None and (track['duration'] or 0)>0 and total+seconds>=threshold:
                    counted_at=start+(end-start)*max(0,threshold-total)/seconds
                total+=seconds;last=max(last,end)
            if old and old['counted_at'] is not None:
                counted_at=min(old['counted_at'],counted_at) if counted_at is not None else old['counted_at']
            played_at=datetime.fromtimestamp(last,timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')[:23]
            repo.update_session(c,total,played_at,counted_at,key)
            count=repo.count(c,track_id)
        return {'id':track_id,'count':count}
