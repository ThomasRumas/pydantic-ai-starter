import { fromDTO, serializeSession, type SessionDTO } from './session.dto'

const DATABASE_NAME = 'signal-sessions'
const STORE_NAME = 'sessions'
const DATABASE_VERSION = 1

function request<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('IndexedDB request failed'))
  })
}

export class SessionDatabase {
  private open(): Promise<IDBDatabase> {
    if (typeof indexedDB === 'undefined') return Promise.reject(new Error('IndexedDB unavailable'))
    return new Promise((resolve, reject) => {
      const opening = indexedDB.open(DATABASE_NAME, DATABASE_VERSION)
      opening.onupgradeneeded = () => {
        if (!opening.result.objectStoreNames.contains(STORE_NAME))
          opening.result.createObjectStore(STORE_NAME, { keyPath: 'id' })
      }
      opening.onsuccess = () => resolve(opening.result)
      opening.onerror = () => reject(opening.error ?? new Error('IndexedDB open failed'))
    })
  }

  private async run<T>(
    mode: IDBTransactionMode,
    action: (store: IDBObjectStore) => IDBRequest<T>,
  ): Promise<T> {
    const db = await this.open()
    try {
      const transaction = db.transaction(STORE_NAME, mode)
      const result = await request(action(transaction.objectStore(STORE_NAME)))
      await new Promise<void>((resolve, reject) => {
        transaction.oncomplete = () => resolve()
        transaction.onerror = () =>
          reject(transaction.error ?? new Error('IndexedDB transaction failed'))
        transaction.onabort = () =>
          reject(transaction.error ?? new Error('IndexedDB transaction aborted'))
      })
      return result
    } finally {
      db.close()
    }
  }

  async create(session: SessionDTO): Promise<void> {
    await this.run('readwrite', (store) => store.add(serializeSession(session)))
  }
  async read(id: string): Promise<SessionDTO | null> {
    return fromDTO(await this.run('readonly', (store) => store.get(id)))
  }
  async update(session: SessionDTO): Promise<void> {
    await this.run('readwrite', (store) => store.put(serializeSession(session)))
  }
  async delete(id: string): Promise<void> {
    await this.run('readwrite', (store) => store.delete(id))
  }
  async list(): Promise<SessionDTO[]> {
    const values = await this.run<unknown[]>('readonly', (store) => store.getAll())
    return values.map(fromDTO).filter((value): value is SessionDTO => value !== null)
  }
  async clear(): Promise<void> {
    await this.run('readwrite', (store) => store.clear())
  }
}
