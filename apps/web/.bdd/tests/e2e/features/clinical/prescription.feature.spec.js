// Generated from: e2e\features\clinical\prescription.feature
import { test } from "playwright-bdd";

test.describe('OPD prescription composer and finalize', () => {

  test('A prescriber can open a prescription composer', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-OPD-02', '@security'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a real doctor user with valid credentials', null, { page }); 
    await When('the user opens the prescription screen for a valid consultation', null, { page }); 
    await Then('the prescription composer shows the consultation context', null, { page }); 
    await And('the form is accessible', null, { page }); 
  });

  test('Submitting requires valid patient and prescriber ids', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-OPD-02', '@security'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a real doctor user with valid credentials', null, { page }); 
    await When('the user opens the prescription screen with invalid ids', null, { page }); 
    await Then('the screen shows a validation error', null, { page }); 
    await And('no prescription is created', null, { page }); 
  });

});

// == technical section ==

test.use({
  $test: [({}, use) => use(test), { scope: 'test', box: true }],
  $uri: [({}, use) => use('e2e\\features\\clinical\\prescription.feature'), { scope: 'test', box: true }],
  $bddFileData: [({}, use) => use(bddFileData), { scope: "test", box: true }],
});

const bddFileData = [ // bdd-data-start
  {"pwTestLine":6,"pickleLine":6,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-OPD-02","@security"],"steps":[{"pwStepLine":7,"gherkinStepLine":7,"keywordType":"Context","textWithKeyword":"Given a real doctor user with valid credentials","stepMatchArguments":[]},{"pwStepLine":8,"gherkinStepLine":8,"keywordType":"Action","textWithKeyword":"When the user opens the prescription screen for a valid consultation","stepMatchArguments":[]},{"pwStepLine":9,"gherkinStepLine":9,"keywordType":"Outcome","textWithKeyword":"Then the prescription composer shows the consultation context","stepMatchArguments":[]},{"pwStepLine":10,"gherkinStepLine":10,"keywordType":"Outcome","textWithKeyword":"And the form is accessible","stepMatchArguments":[]}]},
  {"pwTestLine":13,"pickleLine":13,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-OPD-02","@security"],"steps":[{"pwStepLine":14,"gherkinStepLine":14,"keywordType":"Context","textWithKeyword":"Given a real doctor user with valid credentials","stepMatchArguments":[]},{"pwStepLine":15,"gherkinStepLine":15,"keywordType":"Action","textWithKeyword":"When the user opens the prescription screen with invalid ids","stepMatchArguments":[]},{"pwStepLine":16,"gherkinStepLine":16,"keywordType":"Outcome","textWithKeyword":"Then the screen shows a validation error","stepMatchArguments":[]},{"pwStepLine":17,"gherkinStepLine":17,"keywordType":"Outcome","textWithKeyword":"And no prescription is created","stepMatchArguments":[]}]},
]; // bdd-data-end