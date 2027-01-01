package com.gaifia.mobile

/**
 * Creates a page only on its first visit and retains that instance for the
 * lifetime of its owning Activity. Factories are never evaluated at startup.
 */
internal class LazyPageStore<T : Any>(
    private val factory: (Int) -> T
) {
    private val pages = mutableMapOf<Int, T>()
    private val creationCounts = mutableMapOf<Int, Int>()

    fun get(pageId: Int): T = pages.getOrPut(pageId) {
        creationCounts[pageId] = (creationCounts[pageId] ?: 0) + 1
        factory(pageId)
    }

    /** Drop every non-current view so Android can reclaim its view tree. */
    fun retainOnly(pageId: Int): Set<Int> {
        val removed = pages.keys.filter { it != pageId }.toSet()
        removed.forEach { pages.remove(it) }
        return removed
    }

    fun isCreated(pageId: Int): Boolean = pages.containsKey(pageId)
    fun createdPageIds(): Set<Int> = pages.keys.toSet()
    fun creationCount(pageId: Int): Int = creationCounts[pageId] ?: 0
}
