import { useConnectionCandidates, type ConnectionParams } from '@/lib/queries'
import type { Flight } from '@/models'
import { airportCode } from '@/lib/format'
import { Select } from '@/components/ui/Select'

interface ConnectionSelectProps extends ConnectionParams {
    value?: number
    onChange: (id: number | undefined) => void
    clearable?: boolean
}

function describe(f: Flight): string {
    return [
        [f.date, f.departureTime].filter(Boolean).join(' '),
        f.flightNumber,
        `${airportCode(f.origin)} → ${airportCode(f.destination)}`,
    ]
        .filter(Boolean)
        .join(' · ')
}

export function ConnectionSelect({
    value,
    onChange,
    clearable = true,
    ...params
}: ConnectionSelectProps) {
    const { data: candidates = [], isLoading, isError } = useConnectionCandidates(params)

    const ready = !!(params.date && params.origin && params.destination)
    const unlisted = value && !candidates.some((f) => f.id === value)

    let placeholder = 'Choose'
    if (!ready) placeholder = 'Set date, origin and destination first'
    else if (isLoading) placeholder = 'Searching…'
    else if (isError) placeholder = 'Search failed'
    else if (candidates.length === 0) placeholder = 'No onward flights found'

    return (
        <Select
            aria-label="Connection"
            value={value ?? ''}
            disabled={candidates.length === 0}
            onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}
        >
            {(clearable || !value) && <option value="">{placeholder}</option>}
            {unlisted && <option value={value}>Linked flight #{value}</option>}
            {candidates.map((f) => (
                <option key={f.id} value={f.id}>
                    {describe(f)}
                </option>
            ))}
        </Select>
    )
}
