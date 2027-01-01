package com.gaifia.mobile

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LazyPageStoreTest {
    @Test fun pagesAreNotCreatedUntilRequested() {
        val store = LazyPageStore { page -> "page-$page" }
        assertTrue(store.createdPageIds().isEmpty())
        assertFalse(store.isCreated(2))
        assertEquals(0, store.creationCount(2))
    }

    @Test fun firstVisitCreatesOnceAndLaterVisitsReuseSameInstance() {
        var calls = 0
        val store = LazyPageStore { page -> calls++; Any() }
        val first = store.get(3)
        val second = store.get(3)
        assertTrue(first === second)
        assertEquals(1, calls)
        assertEquals(1, store.creationCount(3))
    }

    @Test fun visitingOnePageDoesNotCreateOtherPages() {
        val store = LazyPageStore { page -> "page-$page" }
        assertEquals("page-1", store.get(1))
        assertEquals(setOf(1), store.createdPageIds())
        assertFalse(store.isCreated(0))
        assertFalse(store.isCreated(2))
    }
}

    @Test fun retainOnlyReleasesOtherPageViewsAndAllowsLazyRecreation() {
        var calls = 0
        val store = LazyPageStore { page -> "page-${page}-${++calls}" }
        val first = store.get(1)
        store.get(2)
        store.get(3)
        assertEquals(setOf(1, 2, 3), store.createdPageIds())
        assertEquals(setOf(2, 3), store.retainOnly(1))
        assertEquals(setOf(1), store.createdPageIds())
        assertEquals(first, store.get(1))
        assertEquals("page-2-4", store.get(2))
        assertEquals(4, calls)
    }
