"""Native queue domain. No player, persistence, transport or audio-device dependencies.

The ordering rules match frontend playback/queue-state.js: shuffled history
has its own cursor even when the current entry has been removed.
"""
import random

MAX_QUEUE = 5000
RANDOM_BATCH = 100
RANDOM_LOW = 20
RANDOM_HISTORY = 100


class NativeQueue:
    def __init__(self):
        self.items = []
        self.index = -1
        self.shuffle = False
        self.repeat = 'off'
        self.order = []
        self.cursor = -1
        self.clear_rolling()

    @property
    def current(self):
        return self.items[self.index] if 0 <= self.index < len(self.items) else None

    def clear_rolling(self):
        self.rolling = None
        self.rolling_total = 0
        self.recent = []

    def reorder(self):
        self.order = list(range(len(self.items))) if self.shuffle else []
        self.cursor = -1
        if self.shuffle:
            random.shuffle(self.order)
            if self.index in self.order:
                self.order.remove(self.index)
                self.order.insert(0, self.index)
                self.cursor = 0

    def replace(self, items, first, shuffle, rolling=None, total=0):
        self.items = list(items)
        self.index = first
        self.shuffle = shuffle
        self.clear_rolling()
        if rolling:
            self.rolling, self.rolling_total = rolling, total
        self.reorder()
        return self.order[0] if shuffle and first < 0 else max(0, first)

    def remember(self, tid):
        if self.rolling and tid:
            self.recent = [x for x in self.recent if x != tid][-(RANDOM_HISTORY-1):] + [tid]

    def select(self, index):
        if not 0 <= index < len(self.items):
            raise ValueError('Invalid queue index')
        if self.shuffle:
            at = self.order.index(index)
            if at > self.cursor + 1:
                self.order.pop(at)
                at = self.cursor + 1
                self.order.insert(at, index)
            self.cursor = at
        self.index = index
        self.remember(self.current['id'])

    def add(self, items, next_=False):
        if len(items) + len(self.items) > MAX_QUEUE:
            raise ValueError('播放队列过长')
        if self.shuffle:
            old = len(self.items)
            self.items.extend(items)
            at = self.cursor + 1 if next_ else len(self.order)
            self.order[at:at] = range(old, len(self.items))
        else:
            at = self.index + 1 if next_ else len(self.items)
            self.items[at:at] = items

    def _remap(self, keep):
        mapping = {old: new for new, old in enumerate(keep)}
        self.cursor = sum(i in mapping for i in self.order[:self.cursor+1]) - 1
        self.order = [mapping[i] for i in self.order if i in mapping]
        self.index = mapping.get(self.index, -1)
        self.items = [self.items[i] for i in keep]

    def remove(self, i):
        self.remember(self.items[i]['id'])
        self._remap([j for j in range(len(self.items)) if j != i])
        if not self.items:
            self.clear_rolling()

    def move(self, i, delta):
        order = self.order if self.shuffle else self.items
        at = self.order.index(i) if self.shuffle else i
        j = at + delta
        if not 0 <= j < len(order):
            return
        order[at], order[j] = order[j], order[at]
        if self.shuffle:
            if self.index >= 0:
                self.cursor = self.order.index(self.index)
        else:
            self.index = j if self.index == at else at if self.index == j else self.index

    def next_index(self, ended=False):
        if ended and self.repeat == 'one' and self.current:
            return self.index
        if self.shuffle:
            if self.cursor + 1 < len(self.order):
                return self.order[self.cursor+1]
            if self.rolling or self.repeat != 'all' or not self.order:
                return -1
            old = self.index
            random.shuffle(self.order)
            if len(self.order) > 1 and self.order[0] == old:
                j = random.randrange(1, len(self.order))
                self.order[0], self.order[j] = self.order[j], self.order[0]
            self.cursor = -1
            return self.order[0]
        if self.index + 1 < len(self.items):
            return self.index + 1
        return 0 if self.items and self.repeat == 'all' else -1

    def previous_index(self):
        if self.shuffle:
            at = self.cursor if self.index < 0 else self.cursor - 1
            return self.order[at] if at >= 0 else -1
        if self.index > 0:
            return self.index - 1
        return len(self.items)-1 if self.items and self.repeat == 'all' else -1

    def toggle_shuffle(self):
        if self.rolling and self.shuffle:
            self.index = self.order.index(self.index) if self.index in self.order else -1
            self.items = [self.items[i] for i in self.order]
        self.clear_rolling()
        self.shuffle = not self.shuffle
        self.reorder()

    def cycle_repeat(self):
        self.repeat = {'off':'all','all':'one','one':'off'}[self.repeat]

    def reset(self):
        self.items = []
        self.index = -1
        self.order = []
        self.cursor = -1
        self.clear_rolling()

    def refill_request(self):
        if not self.rolling:
            return None
        if self.cursor > RANDOM_HISTORY:
            keep = set(self.order[self.cursor-50:])
            self._remap([i for i in range(len(self.items)) if i in keep])
        pending = self.order[self.cursor+1:]
        if len(pending) > RANDOM_LOW:
            return None
        exclude = list(dict.fromkeys(([self.current['id']] if self.current else []) + [self.items[i]['id'] for i in pending]))
        return self.rolling, exclude, list(self.recent), RANDOM_BATCH-len(pending)

    def accept_refill(self, result, exclude, limit):
        self.rolling_total = result['total']
        seen = set(exclude)
        room = min(limit, MAX_QUEUE-len(self.items))
        additions = []
        for t in result['items']:
            if len(additions) >= room:
                break
            if t['available'] and t['id'] not in seen:
                seen.add(t['id'])
                additions.append(t)
        old = len(self.items)
        self.items.extend(additions)
        self.order.extend(range(old, len(self.items)))

    def snapshot(self):
        return {'queue':self.items,'index':self.index,'shuffle':self.shuffle,'repeat':self.repeat,
                'shuffleOrder':self.order,'shuffleCursor':self.cursor,'rollingSelection':self.rolling,
                'rollingTotal':self.rolling_total}

    def saved(self):
        return {'tracks':[t['id'] for t in self.items],'index':self.index,'repeat':self.repeat,
                'shuffle':self.shuffle,'order':self.order,'cursor':self.cursor,'rolling':self.rolling,
                'rolling_total':self.rolling_total,'recent':self.recent}

    def restore(self, data, track):
        ids, old_index = data['tracks'], data['index']
        if not isinstance(ids, list) or len(ids) > MAX_QUEUE:
            raise ValueError('Invalid saved queue')
        items, mapping = [], {}
        for i, tid in enumerate(ids):
            try:
                value = track(tid)
                if value['available']:
                    mapping[i] = len(items)
                    items.append(value)
            except (KeyError, ValueError, TypeError):
                continue
        self.items = items
        self.index = mapping.get(old_index, -1)
        self.repeat = data['repeat'] if data['repeat'] in ('off','all','one') else 'off'
        self.shuffle = data['shuffle'] is True
        self.order, self.cursor = [], -1
        if self.shuffle:
            old_order = data['order']
            # Older saved sessions have no independent cursor. Their current
            # entry is the only available evidence of the previous position.
            old_cursor = data.get('cursor', old_order.index(old_index) if old_index in old_order else -1)
            if type(old_cursor) is int and -1 <= old_cursor < len(old_order):
                self.order = [mapping[i] for i in old_order if i in mapping]
                self.cursor = sum(i in mapping for i in old_order[:old_cursor+1])-1
            if sorted(self.order) != list(range(len(items))) or (self.index >= 0 and (self.cursor < 0 or self.order[self.cursor] != self.index)):
                self.reorder()
        self.clear_rolling()
        if self.shuffle and data.get('rolling'):
            self.rolling = data['rolling']
            self.rolling_total = data.get('rolling_total', 0)
            self.recent = data.get('recent', [])[:RANDOM_HISTORY]
