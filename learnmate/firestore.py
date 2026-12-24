"""The few Firestore operations the replica needs."""

import json
from typing import Any, Callable, Dict, List, Optional, Tuple

from google.cloud import firestore

Head = Optional[Dict[str, Any]]
_TIMEOUT = 30


class FirestoreStore:
    """Everything lives under one document, `learnmate/{namespace}`, which also holds the current state."""

    def __init__(self, client: firestore.Client, namespace: str):
        self._client = client
        self._root = client.collection("learnmate").document(namespace)

    @classmethod
    def connect(cls, credentials: str, namespace: str) -> "FirestoreStore":
        if not credentials:
            return cls(firestore.Client(project="learnmate-local"), namespace)
        return cls(firestore.Client.from_service_account_info(json.loads(credentials)), namespace)

    def _reference(self, path: str):
        return self._client.document(self._root.path + "/" + path)

    def head(self) -> Head:
        return self._root.get(timeout=_TIMEOUT).to_dict()

    def transact(self, change: Callable[[Head], Tuple[Head, Dict[str, Dict[str, Any]]]]) -> Head:
        """Change the state and add documents together. Returns the new state, or None if there was no change."""
        @firestore.transactional
        def step(transaction):
            state, documents = change(self._root.get(transaction=transaction, timeout=_TIMEOUT).to_dict())
            if state is not None:
                transaction.set(self._root, state)
            for path, content in documents.items():
                transaction.set(self._reference(path), content)
            return state
        return step(self._client.transaction())

    def put(self, path: str, content: Dict[str, Any]) -> None:
        self._reference(path).set(content, timeout=_TIMEOUT)

    def get(self, paths: List[str]) -> Dict[str, Dict[str, Any]]:
        start = len(self._root.path) + 1
        found = self._client.get_all([self._reference(path) for path in paths], timeout=_TIMEOUT * 4) if paths else []
        return {item.reference.path[start:]: item.to_dict() for item in found if item.exists}

    def delete(self, paths: List[str]) -> None:
        for start in range(0, len(paths), 400):
            batch = self._client.batch()
            for path in paths[start:start + 400]:
                batch.delete(self._reference(path))
            batch.commit(timeout=_TIMEOUT)

    def watch(self, changed: Callable[[Dict[str, Any]], None]) -> Callable[[], None]:
        def callback(documents, _changes, _time):
            for document in documents:
                if document.exists:
                    changed(document.to_dict())
        return self._root.on_snapshot(callback).unsubscribe
