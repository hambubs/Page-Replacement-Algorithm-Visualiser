% Independent MATLAB oracle for all six page-replacement policies.
% Run from any directory; paths are resolved relative to this script.
% This file deliberately shares no implementation or helper with prv.algorithms.
%
% Documented specification implemented here:
%   FIFO    evict the resident page with the oldest load time.
%   LRU     evict the resident page with the oldest last reference.
%   Optimal evict the resident page whose next use is farthest away; a page
%           that is never used again counts as infinitely far; ties use the
%           lowest page number.
%   LFU     evict the resident page with the lowest reference count; ties use
%           the oldest last reference, then the lowest page number.
%   MRU     evict the resident page with the newest last reference; ties use
%           the lowest page number.
%   Clock   second chance: every frame owns a reference bit. A hit sets the
%           bit of the referenced frame. A load sets the bit of the loaded
%           frame and leaves the hand on the next slot clockwise. On a fault
%           the hand scans clockwise, clearing every bit of 1 it passes, and
%           evicts the first frame whose bit is 0; the loaded page then gets
%           bit 1 and the hand advances past that slot.

scriptPath = mfilename('fullpath');
toolsDirectory = fileparts(scriptPath);
projectRoot = fileparts(toolsDirectory);
workloadPath = fullfile(projectRoot, 'samples', 'workloads.csv');
outputDirectory = fullfile(projectRoot, 'artifacts');
outputPath = fullfile(outputDirectory, 'matlab_oracle.csv');

if ~isfile(workloadPath)
    error('Oracle workload file not found: %s', workloadPath);
end
if ~isfolder(outputDirectory)
    mkdir(outputDirectory);
end

importOptions = detectImportOptions(workloadPath, 'TextType', 'string');
importOptions = setvartype(importOptions, {'name', 'reference'}, 'string');
importOptions = setvartype(importOptions, 'frames', 'double');
workloads = readtable(workloadPath, importOptions);

rowCount = height(workloads) * 6;
names = strings(rowCount, 1);
algorithms = strings(rowCount, 1);
faultCounts = zeros(rowCount, 1);
outputRow = 0;

for workloadRow = 1:height(workloads)
    tokens = strsplit(strtrim(workloads.reference(workloadRow)));
    pages = reshape(str2double(tokens), 1, []);
    frameCount = workloads.frames(workloadRow);
    if isempty(pages) || any(isnan(pages))
        error('Invalid reference string in workload: %s', workloads.name(workloadRow));
    end

    policyNames = ["FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock"];
    for policyIndex = 1:numel(policyNames)
        outputRow = outputRow + 1;
        names(outputRow) = workloads.name(workloadRow);
        algorithms(outputRow) = policyNames(policyIndex);
        switch policyNames(policyIndex)
            case "FIFO"
                faultCounts(outputRow) = fifoOracle(pages, frameCount);
            case "LRU"
                faultCounts(outputRow) = lruOracle(pages, frameCount);
            case "Optimal"
                faultCounts(outputRow) = optimalOracle(pages, frameCount);
            case "LFU"
                faultCounts(outputRow) = lfuOracle(pages, frameCount);
            case "MRU"
                faultCounts(outputRow) = mruOracle(pages, frameCount);
            case "Clock"
                faultCounts(outputRow) = clockOracle(pages, frameCount);
        end
    end
end

oracle = table(names, algorithms, faultCounts, ...
    'VariableNames', {'name', 'algorithm', 'faults'});
writetable(oracle, outputPath);

fprintf('\nIndependent MATLAB page-fault oracle\n');
fprintf('MATLAB version: %s\n', version);
fprintf('Script path: %s\n', scriptPath);
fprintf('Workload path: %s\n', workloadPath);
disp(oracle);
fprintf('Wrote %d rows to %s\n', height(oracle), outputPath);

function faults = fifoOracle(pages, frameCount)
%FIFOORACLE Slot array plus a circular arrival queue (no engine helpers).
    frames = nan(1, frameCount);
    queue = zeros(1, frameCount);
    head = 1;
    tail = 1;
    faults = 0;

    for page = pages
        if any(frames == page)
            continue;
        end
        faults = faults + 1;
        emptySlot = find(isnan(frames), 1, 'first');
        if ~isempty(emptySlot)
            frames(emptySlot) = page;
            queue(tail) = page;
            tail = mod(tail, frameCount) + 1;
        else
            victim = queue(head);
            head = mod(head, frameCount) + 1;
            victimSlot = find(frames == victim, 1, 'first');
            frames(victimSlot) = page;
            queue(tail) = page;
            tail = mod(tail, frameCount) + 1;
        end
    end
end

function faults = lruOracle(pages, frameCount)
%LRUORACLE A containers.Map stores each resident page's last access time.
    frames = nan(1, frameCount);
    lastUsed = containers.Map('KeyType', 'double', 'ValueType', 'double');
    faults = 0;

    for step = 1:numel(pages)
        page = pages(step);
        if isKey(lastUsed, page)
            lastUsed(page) = step;
            continue;
        end
        faults = faults + 1;
        emptySlot = find(isnan(frames), 1, 'first');
        if ~isempty(emptySlot)
            frames(emptySlot) = page;
        else
            oldestTime = inf;
            victimSlot = 1;
            for slot = 1:frameCount
                usedAt = lastUsed(frames(slot));
                if usedAt < oldestTime
                    oldestTime = usedAt;
                    victimSlot = slot;
                end
            end
            remove(lastUsed, frames(victimSlot));
            frames(victimSlot) = page;
        end
        lastUsed(page) = step;
    end
end

function faults = optimalOracle(pages, frameCount)
%OPTIMALORACLE Farthest future use; never = Inf; ties use lowest page.
    frames = nan(1, frameCount);
    faults = 0;

    for step = 1:numel(pages)
        page = pages(step);
        if any(frames == page)
            continue;
        end
        faults = faults + 1;
        emptySlot = find(isnan(frames), 1, 'first');
        if ~isempty(emptySlot)
            frames(emptySlot) = page;
            continue;
        end

        victimSlot = 1;
        farthestUse = -inf;
        victimPage = inf;
        for slot = 1:frameCount
            resident = frames(slot);
            nextUse = inf;
            for futureStep = (step + 1):numel(pages)
                if pages(futureStep) == resident
                    nextUse = futureStep;
                    break;
                end
            end
            if nextUse > farthestUse || ...
                    (nextUse == farthestUse && resident < victimPage)
                farthestUse = nextUse;
                victimPage = resident;
                victimSlot = slot;
            end
        end
        frames(victimSlot) = page;
    end
end

function faults = lfuOracle(pages, frameCount)
%LFUORACLE Reference counts in a containers.Map; ties use oldest last use,
%then the lowest page number.
    frames = nan(1, frameCount);
    counts = containers.Map('KeyType', 'double', 'ValueType', 'double');
    lastUsed = containers.Map('KeyType', 'double', 'ValueType', 'double');
    faults = 0;

    for step = 1:numel(pages)
        page = pages(step);
        if isKey(counts, page)
            counts(page) = counts(page) + 1;
            lastUsed(page) = step;
            continue;
        end
        faults = faults + 1;
        emptySlot = find(isnan(frames), 1, 'first');
        if ~isempty(emptySlot)
            frames(emptySlot) = page;
        else
            victimSlot = 1;
            bestCount = inf;
            bestTime = inf;
            bestPage = inf;
            for slot = 1:frameCount
                resident = frames(slot);
                if counts(resident) < bestCount || ...
                        (counts(resident) == bestCount && lastUsed(resident) < bestTime) || ...
                        (counts(resident) == bestCount && lastUsed(resident) == bestTime && resident < bestPage)
                    bestCount = counts(resident);
                    bestTime = lastUsed(resident);
                    bestPage = resident;
                    victimSlot = slot;
                end
            end
            remove(counts, frames(victimSlot));
            remove(lastUsed, frames(victimSlot));
            frames(victimSlot) = page;
        end
        counts(page) = 1;
        lastUsed(page) = step;
    end
end

function faults = mruOracle(pages, frameCount)
%MRUORACLE Evicts the most recently referenced page; ties use the lowest page
%number.
    frames = nan(1, frameCount);
    lastUsed = containers.Map('KeyType', 'double', 'ValueType', 'double');
    faults = 0;

    for step = 1:numel(pages)
        page = pages(step);
        if isKey(lastUsed, page)
            lastUsed(page) = step;
            continue;
        end
        faults = faults + 1;
        emptySlot = find(isnan(frames), 1, 'first');
        if ~isempty(emptySlot)
            frames(emptySlot) = page;
        else
            victimSlot = 1;
            newestTime = -inf;
            victimPage = inf;
            for slot = 1:frameCount
                resident = frames(slot);
                if lastUsed(resident) > newestTime || ...
                        (lastUsed(resident) == newestTime && resident < victimPage)
                    newestTime = lastUsed(resident);
                    victimPage = resident;
                    victimSlot = slot;
                end
            end
            remove(lastUsed, frames(victimSlot));
            frames(victimSlot) = page;
        end
        lastUsed(page) = step;
    end
end

function faults = clockOracle(pages, frameCount)
%CLOCKORACLE Second chance with a reference bit per frame and a clockwise
%hand. The hand clears every bit of 1 it passes and evicts the first frame
%whose bit is 0.
    frames = nan(1, frameCount);
    referenceBits = zeros(1, frameCount);
    hand = 1;
    faults = 0;

    for page = pages
        hitSlot = find(frames == page, 1, 'first');
        if ~isempty(hitSlot)
            referenceBits(hitSlot) = 1;
            continue;
        end
        faults = faults + 1;
        emptySlot = find(isnan(frames), 1, 'first');
        if ~isempty(emptySlot)
            victimSlot = emptySlot;
        else
            victimSlot = 0;
            for scan = 1:(2 * frameCount)
                if referenceBits(hand) == 0
                    victimSlot = hand;
                    break;
                end
                referenceBits(hand) = 0;
                hand = mod(hand, frameCount) + 1;
            end
            if victimSlot == 0
                error('Clock oracle could not find a victim.');
            end
            hand = mod(victimSlot, frameCount) + 1;
        end
        frames(victimSlot) = page;
        referenceBits(victimSlot) = 1;
        hand = mod(victimSlot, frameCount) + 1;
    end
end
