// Generated from: e2e\features\reception\visit_checkin.feature
import { test } from "playwright-bdd";

test.describe('OPD visit check-in', () => {

  test('Reception can open the visit check-in screen', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-REC-04', '@security'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a real reception user with valid credentials', null, { page }); 
    await When('the user opens the visit check-in screen', null, { page }); 
    await Then('the check-in form shows patient context and visit details', null, { page }); 
    await And('the form is accessible', null, { page }); 
  });

  test('Check-in rejects an invalid patient id', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-REC-04', '@security'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a real reception user with valid credentials', null, { page }); 
    await When('the user opens the visit check-in screen', null, { page }); 
    await And('the user enters a non-uuid patient id', null, { page }); 
    await And('the user submits the check-in', null, { page }); 
    await Then('the screen shows a validation error', null, { page }); 
    await And('no visit is created', null, { page }); 
  });

});

// == technical section ==

test.use({
  $test: [({}, use) => use(test), { scope: 'test', box: true }],
  $uri: [({}, use) => use('e2e\\features\\reception\\visit_checkin.feature'), { scope: 'test', box: true }],
  $bddFileData: [({}, use) => use(bddFileData), { scope: "test", box: true }],
});

const bddFileData = [ // bdd-data-start
  {"pwTestLine":6,"pickleLine":6,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-REC-04","@security"],"steps":[{"pwStepLine":7,"gherkinStepLine":7,"keywordType":"Context","textWithKeyword":"Given a real reception user with valid credentials","stepMatchArguments":[]},{"pwStepLine":8,"gherkinStepLine":8,"keywordType":"Action","textWithKeyword":"When the user opens the visit check-in screen","stepMatchArguments":[]},{"pwStepLine":9,"gherkinStepLine":9,"keywordType":"Outcome","textWithKeyword":"Then the check-in form shows patient context and visit details","stepMatchArguments":[]},{"pwStepLine":10,"gherkinStepLine":10,"keywordType":"Outcome","textWithKeyword":"And the form is accessible","stepMatchArguments":[]}]},
  {"pwTestLine":13,"pickleLine":13,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-REC-04","@security"],"steps":[{"pwStepLine":14,"gherkinStepLine":14,"keywordType":"Context","textWithKeyword":"Given a real reception user with valid credentials","stepMatchArguments":[]},{"pwStepLine":15,"gherkinStepLine":15,"keywordType":"Action","textWithKeyword":"When the user opens the visit check-in screen","stepMatchArguments":[]},{"pwStepLine":16,"gherkinStepLine":16,"keywordType":"Action","textWithKeyword":"And the user enters a non-uuid patient id","stepMatchArguments":[]},{"pwStepLine":17,"gherkinStepLine":17,"keywordType":"Action","textWithKeyword":"And the user submits the check-in","stepMatchArguments":[]},{"pwStepLine":18,"gherkinStepLine":18,"keywordType":"Outcome","textWithKeyword":"Then the screen shows a validation error","stepMatchArguments":[]},{"pwStepLine":19,"gherkinStepLine":19,"keywordType":"Outcome","textWithKeyword":"And no visit is created","stepMatchArguments":[]}]},
]; // bdd-data-end