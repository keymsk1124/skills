# UI Test Map Example

## Source to classes to run

| Changed source file or folder | Classes or groups to run |
|---|---|
| `Views/ItemList.swift` | `ListFlow`, `DetailFlow` |
| `Views/ItemDetail.swift` | `DetailFlow` |

When you change a screen or source file that has no row, add the matching row to the map before running tests.

## Class to screen and main tests

| Class or group | Screen or area | Main tests |
|---|---|---|
| `ListFlow` | 01 List | `testFilterItems` |
| `DetailFlow` | 01 List, 02 Detail | `testOpenItemFromList` |
